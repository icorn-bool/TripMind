"""
深度分析工具 — 基于低温度 LLM 的推理引擎
"""
from openai import AsyncOpenAI
import json
from typing import Dict, Any, Optional

from ..config.settings import (
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_PROVIDER,
    LLM_TIMEOUT_SECONDS,
    LLM_MAX_RETRIES,
    ANALYSIS_MODEL,
    ANALYSIS_TEMPERATURE,
)
from ..config.prompts import DEEP_ANALYSIS_PROMPT_TEMPLATE


class DeepAnalysisEngine:
    """深度分析引擎（低温度推理）"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        module: str = "deep_strategy",
    ):
        self.client = AsyncOpenAI(
            base_url=base_url or LLM_BASE_URL,
            api_key=api_key or LLM_API_KEY,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=LLM_MAX_RETRIES,
        )
        # 从配置服务读取模型和温度（支持运行时切换）
        try:
            from app.services.model_config_service import get_module_config
            cfg = get_module_config(module)
            self.model = cfg.get("model", ANALYSIS_MODEL)
            self.temperature = cfg.get("temperature", ANALYSIS_TEMPERATURE)
        except Exception:
            self.model = ANALYSIS_MODEL
            self.temperature = ANALYSIS_TEMPERATURE

    async def analyze(
        self,
        problem: str,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """深度分析复杂问题

        Args:
            problem: 需要分析的问题
            context: 上下文信息

        Returns:
            JSON格式的分析结果
        """
        prompt = DEEP_ANALYSIS_PROMPT_TEMPLATE.format(
            problem=problem,
            context=json.dumps(context or {}, ensure_ascii=False, indent=2)
        )

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                extra_body={"thinking": {"type": "disabled"}} if LLM_PROVIDER == "deepseek" else {},
            )

            return response.choices[0].message.content
        except Exception as e:
            error_result = {
                "analysis": f"分析失败: {str(e)}",
                "constraints": [],
                "suggestions": [],
                "reasoning": "无法完成深度分析"
            }
            return json.dumps(error_result, ensure_ascii=False)

    async def optimize_route(
        self,
        destinations: list,
        budget: float,
        days: int
    ) -> Dict[str, Any]:
        """优化旅行路线"""
        problem = f"""
        请优化以下旅行路线：
        - 目的地清单: {', '.join(destinations)}
        - 预算限制: {budget}元
        - 时间限制: {days}天

        要求：在预算和时间限制内，给出最优的游览顺序和每个地点的停留时间。
        """

        context = {
            "destinations": destinations,
            "budget": budget,
            "days": days
        }

        result = await self.analyze(problem, context)

        try:
            return json.loads(result)
        except:
            return {"error": "优化失败", "raw_response": result}


# 全局实例
_analysis_instance = None


def get_analysis_instance() -> DeepAnalysisEngine:
    """获取全局深度分析引擎实例"""
    global _analysis_instance
    if _analysis_instance is None:
        _analysis_instance = DeepAnalysisEngine()
    return _analysis_instance
