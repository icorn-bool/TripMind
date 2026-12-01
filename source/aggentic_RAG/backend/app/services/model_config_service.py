"""
模型配置服务 — 运行时可切换各模块使用的 LLM 模型

配置存储在 SQLite system_config 表中，key 格式为 "model:<module>"。
每个模块的配置为 {"model": "模型名", "temperature": 0.7, "label": "显示名"}。
"""
from __future__ import annotations
import json
import logging
from typing import Dict, Any, Optional
from app.database import get_db, DEFAULT_MODEL_CONFIG

logger = logging.getLogger("travel-api")

# 模块 → 默认配置的映射
_MODULE_DEFAULTS = DEFAULT_MODEL_CONFIG

# LLM 实例缓存：{(model, temperature): ChatOpenAI}
_llm_cache: Dict[tuple, Any] = {}
_config_version: int = 0  # 配置变更时递增，用于使缓存失效


def _effective_config(module: str, cfg: dict) -> dict:
    from travel_agent.config.settings import LLM_PROVIDER, LLM_DEFAULT_MODEL, LLM_ANALYSIS_MODEL
    result = dict(cfg)
    # Migrate only the upstream default at read time; retain explicit user choices.
    if LLM_PROVIDER == "deepseek" and result.get("model") == "glm-5.1":
        result["model"] = LLM_ANALYSIS_MODEL if module in {"deep_strategy", "deep_optimization"} else LLM_DEFAULT_MODEL
    return result


def get_model_config() -> Dict[str, Dict[str, Any]]:
    """读取所有模块的模型配置"""
    db = get_db()
    rows = db.execute(
        "SELECT key, value FROM system_config WHERE key LIKE 'model:%'"
    ).fetchall()
    db.close()

    config = {}
    for row in rows:
        module = row["key"].replace("model:", "")
        try:
            config[module] = json.loads(row["value"])
        except Exception:
            config[module] = _MODULE_DEFAULTS.get(module, {"model": "glm-5.1", "temperature": 0.7})

    # 补充缺失的默认模块
    for module, default in _MODULE_DEFAULTS.items():
        if module not in config:
            config[module] = default

    return {module: _effective_config(module, cfg) for module, cfg in config.items()}


def get_module_config(module: str) -> Dict[str, Any]:
    """获取单个模块的模型配置"""
    db = get_db()
    row = db.execute(
        "SELECT value FROM system_config WHERE key = ?", (f"model:{module}",)
    ).fetchone()
    db.close()

    if row:
        try:
            return _effective_config(module, json.loads(row["value"]))
        except Exception:
            pass
    return _effective_config(module, _MODULE_DEFAULTS.get(module, {"model": "glm-5.1", "temperature": 0.7}))


def update_model_config(updates: Dict[str, Dict[str, Any]]):
    """批量更新模块的模型配置

    Args:
        updates: {module_name: {"model": "...", "temperature": 0.7}}
    """
    global _config_version
    db = get_db()
    for module, cfg in updates.items():
        if module not in _MODULE_DEFAULTS:
            continue
        # 合并：保留 label，只更新 model 和 temperature
        existing = get_module_config(module)
        existing["model"] = cfg.get("model", existing.get("model", "glm-5.1"))
        if "temperature" in cfg:
            existing["temperature"] = float(cfg["temperature"])
        db.execute(
            """INSERT INTO system_config (key, value, updated_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP""",
            (f"model:{module}", json.dumps(existing, ensure_ascii=False)),
        )
    db.commit()
    db.close()
    _config_version += 1
    # 清空 LLM 缓存，下次使用时重建
    _llm_cache.clear()
    logger.info(f"[model_config] 配置已更新，版本 {_config_version}")


def get_llm_for_module(module: str):
    """根据模块名获取对应的 ChatOpenAI 实例（带缓存）

    Args:
        module: 模块名，如 "planner", "deep_strategy", "react_thought", "synthesizer", "preference"

    Returns:
        ChatOpenAI 实例
    """
    from langchain_openai import ChatOpenAI
    from travel_agent.config.settings import LLM_API_KEY, LLM_BASE_URL, LLM_PROVIDER, LLM_TIMEOUT_SECONDS, LLM_MAX_RETRIES

    cfg = get_module_config(module)
    model_name = cfg.get("model", "glm-5.1")
    temperature = cfg.get("temperature", 0.7)

    if not LLM_API_KEY:
        raise ValueError(f"{LLM_PROVIDER} API key is missing; configure the local .env file")
    # Callbacks carry module attribution, so modules cannot share a cached client.
    import hashlib
    cache_key = (module, model_name, temperature, LLM_BASE_URL, hashlib.sha256(LLM_API_KEY.encode()).digest())
    if cache_key in _llm_cache:
        return _llm_cache[cache_key]

    # 创建费用追踪回调
    from app.services.cost_tracker import get_cost_callback
    callback = get_cost_callback(module=module)

    llm = ChatOpenAI(
        model=model_name,
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        temperature=temperature,
        callbacks=[callback],
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=LLM_MAX_RETRIES,
        use_responses_api=False,
        extra_body={"thinking": {"type": "disabled"}} if LLM_PROVIDER == "deepseek" else {},
    )
    _llm_cache[cache_key] = llm
    logger.info(f"[model_config] 创建 LLM: module={module}, model={model_name}, temp={temperature}")
    return llm


def get_analysis_llm():
    """获取深度分析 LLM（兼容旧接口）"""
    return get_llm_for_module("deep_strategy")
