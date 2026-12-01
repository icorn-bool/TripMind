"""
Token 级成本追踪与预算控制

每次 LLM 调用记录 Token 消耗和费用，支持预算上限自动降级。
"""
from __future__ import annotations
import logging
from contextvars import ContextVar
from typing import Optional, Dict, Any, List
from app.database import get_db

logger = logging.getLogger("travel-api")

# 当前会话上下文（线程安全）
_session_ctx = ContextVar("llm_session_context", default=(None, None))


def set_session_context(session_id: int = None, user_id: int = None):
    """设置当前会话上下文，供回调使用"""
    _session_ctx.set((session_id, user_id))


def get_session_context() -> tuple:
    return _session_ctx.get()

logger = logging.getLogger("travel-api")

# 模型价格表（元/千 Token，输入+输出平均）
MODEL_PRICING: Dict[str, Dict[str, float]] = {
    "glm-5.1":        {"input": 0.002, "output": 0.006},
    "deepseek-v3":    {"input": 0.001, "output": 0.002},
    "deepseek-r1":    {"input": 0.004, "output": 0.016},
    "qwen-max":       {"input": 0.02,  "output": 0.06},
    "qwen-plus":      {"input": 0.004, "output": 0.012},
    "qwen-turbo":     {"input": 0.001, "output": 0.002},
    "gpt-4o":         {"input": 0.018, "output": 0.054},
    "gpt-4o-mini":    {"input": 0.001, "output": 0.003},
}

DEFAULT_PRICING = {"input": 0.002, "output": 0.006}  # 默认价格


def calculate_cost(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    """计算 LLM 调用费用（元）"""
    pricing = MODEL_PRICING.get(model_name, DEFAULT_PRICING)
    input_cost = (prompt_tokens / 1000) * pricing["input"]
    output_cost = (completion_tokens / 1000) * pricing["output"]
    return round(input_cost + output_cost, 6)


def estimate_cost(model_name: str, prompt_chars: int, max_output_chars: int = 2000) -> float:
    """粗略估算费用（基于字符数，1 中文字 ≈ 1.5 token）"""
    est_prompt_tokens = int(prompt_chars * 1.5)
    est_output_tokens = int(max_output_chars * 1.5)
    return calculate_cost(model_name, est_prompt_tokens, est_output_tokens)


def record_cost(
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    session_id: Optional[int] = None,
    user_id: Optional[int] = None,
    module: str = "",
) -> float:
    """记录一次 LLM 调用的费用，返回本次费用"""
    cost = calculate_cost(model_name, prompt_tokens, completion_tokens)

    try:
        db = get_db()
        db.execute(
            """INSERT INTO llm_costs (session_id, user_id, model_name, prompt_tokens, completion_tokens, cost, module)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (session_id, user_id, model_name, prompt_tokens, completion_tokens, cost, module),
        )
        db.commit()
        db.close()
    except Exception as e:
        logger.warning(f"[cost] 记录费用失败: {e}")

    return cost


def get_session_cost(session_id: int) -> float:
    """获取某会话的总费用"""
    try:
        db = get_db()
        row = db.execute(
            "SELECT COALESCE(SUM(cost), 0) FROM llm_costs WHERE session_id = ?", (session_id,)
        ).fetchone()
        db.close()
        return row[0] if row else 0.0
    except Exception:
        return 0.0


def get_user_total_cost(user_id: int) -> float:
    """获取某用户的总费用"""
    try:
        db = get_db()
        row = db.execute(
            "SELECT COALESCE(SUM(cost), 0) FROM llm_costs WHERE user_id = ?", (user_id,)
        ).fetchone()
        db.close()
        return row[0] if row else 0.0
    except Exception:
        return 0.0


class BudgetController:
    """预算控制器 — 追踪剩余预算，决定是否降级"""

    def __init__(self, max_cost: float = 0, session_id: int = None, user_id: int = None):
        self.max_cost = max_cost  # 0 = 不限制
        self.session_id = session_id
        self.user_id = user_id
        self.spent = 0.0

    @property
    def remaining(self) -> float:
        if self.max_cost <= 0:
            return float("inf")
        return max(0, self.max_cost - self.spent)

    @property
    def is_over_budget(self) -> bool:
        return self.max_cost > 0 and self.spent >= self.max_cost

    def should_downgrade(self, estimated_cost: float) -> bool:
        """是否应该降级模型"""
        if self.max_cost <= 0:
            return False
        return (self.spent + estimated_cost) > self.max_cost * 0.9  # 90% 阈值

    def should_skip_reflection(self) -> bool:
        """是否应该跳过反思节点"""
        if self.max_cost <= 0:
            return False
        return self.spent >= self.max_cost * 0.8  # 80% 阈值

    def record(self, model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
        """记录一次调用并返回费用"""
        cost = record_cost(model_name, prompt_tokens, completion_tokens,
                          self.session_id, self.user_id)
        self.spent += cost
        return cost

    def get_cheaper_model(self, current_model: str) -> str:
        """获取更便宜的替代模型"""
        from travel_agent.config.settings import LLM_PROVIDER, LLM_DEFAULT_MODEL
        if LLM_PROVIDER == "deepseek":
            # Never switch provider behind the user's selected API key.
            return LLM_DEFAULT_MODEL
        downgrade_map = {
            "deepseek-r1": "glm-5.1",
            "qwen-max": "qwen-plus",
            "qwen-plus": "glm-5.1",
            "gpt-4o": "gpt-4o-mini",
            "deepseek-v3": "qwen-turbo",
        }
        return downgrade_map.get(current_model, "glm-5.1")


# ========== LangChain 回调：自动记录每次 LLM 调用的 Token 消耗 ==========

from langchain_core.callbacks import BaseCallbackHandler


class CostTrackingCallback(BaseCallbackHandler):
    """LangChain 回调 — 自动记录 LLM 调用的 token 消耗和费用"""

    def __init__(self, module: str = ""):
        super().__init__()
        self.module = module

    def on_llm_end(self, response, **kwargs):
        """LLM 调用完成时自动调用"""
        try:
            usage = None
            llm_output = getattr(response, "llm_output", None)
            if llm_output and isinstance(llm_output, dict):
                usage = llm_output.get("token_usage") or llm_output.get("usage")

            if not usage:
                for gen_list in getattr(response, "generations", []):
                    for gen in gen_list:
                        msg = getattr(gen, "message", None)
                        if msg and hasattr(msg, "usage_metadata") and msg.usage_metadata:
                            usage = {
                                "prompt_tokens": msg.usage_metadata.get("input_tokens", 0),
                                "completion_tokens": msg.usage_metadata.get("output_tokens", 0),
                            }
                            break
                    if usage:
                        break

            if not usage:
                return

            prompt_tokens = usage.get("prompt_tokens", 0) or usage.get("input_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0) or usage.get("output_tokens", 0)
            if prompt_tokens == 0 and completion_tokens == 0:
                return

            model_name = "unknown"
            if llm_output and isinstance(llm_output, dict):
                model_name = llm_output.get("model_name", "unknown")
            if model_name == "unknown":
                serialized = kwargs.get("serialized", {})
                if isinstance(serialized, dict):
                    model_name = serialized.get("kwargs", {}).get("model_name", "unknown")

            session_id, user_id = get_session_context()
            cost = record_cost(model_name, prompt_tokens, completion_tokens,
                              session_id, user_id, self.module)
            logger.info(f"[cost] {model_name} prompt={prompt_tokens} completion={completion_tokens} cost=¥{cost:.4f} module={self.module}")
        except Exception as e:
            logger.debug(f"[cost] callback error: {e}")


def get_cost_callback(module: str = "") -> CostTrackingCallback:
    """获取费用追踪回调实例"""
    return CostTrackingCallback(module=module)
