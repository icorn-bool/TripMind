from fastapi import APIRouter, Depends
from app.routers.auth import require_admin
from app.schemas.auth import UserInfo
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional

# 导入配置（不暴露 API Key）
try:
    from travel_agent.config.settings import (
        QWEN3_MODEL,
        ANALYSIS_MODEL,
        MCP_CONFIG_PATH,
        CHROMA_PERSIST_DIR,
        RAG_CHUNK_SIZE,
        RAG_SEARCH_K,
        RAG_BATCH_SIZE,
    )
except ImportError:
    QWEN3_MODEL = "unknown"
    ANALYSIS_MODEL = "unknown"
    MCP_CONFIG_PATH = "unknown"
    CHROMA_PERSIST_DIR = "unknown"
    RAG_CHUNK_SIZE = 500
    RAG_SEARCH_K = 3
    RAG_BATCH_SIZE = 10

router = APIRouter()


@router.get("/config")
async def get_config():
    """获取系统配置（不包含 API Key）"""
    return {
        "llm": {
            "model": QWEN3_MODEL,
            "analysis_model": ANALYSIS_MODEL,
        },
        "rag": {
            "chunk_size": RAG_CHUNK_SIZE,
            "search_k": RAG_SEARCH_K,
            "batch_size": RAG_BATCH_SIZE,
            "persist_dir": str(CHROMA_PERSIST_DIR) if CHROMA_PERSIST_DIR != "unknown" else "unknown",
        },
        "mcp": {
            "config_path": str(MCP_CONFIG_PATH) if MCP_CONFIG_PATH != "unknown" else "unknown",
        },
    }


# ========== 模型配置 API ==========

AVAILABLE_MODELS = [
    "deepseek-flash",
    "deepseek-v4-pro",
    "glm-5.1",
    "deepseek-v3",
    "deepseek-r1",
    "qwen-max",
    "qwen-plus",
    "qwen-turbo",
    "gpt-4o",
    "gpt-4o-mini",
    "claude-3-5-sonnet",
]


class ModelUpdateRequest(BaseModel):
    """模型配置更新请求"""
    models: Dict[str, Dict[str, Any]] = Field(
        ...,
        description="模块→配置映射，如 {\"planner\": {\"model\": \"glm-5.1\", \"temperature\": 0.7}}"
    )


@router.get("/config/models")
async def get_models_config():
    """获取所有模块的模型配置"""
    from app.services.model_config_service import get_model_config
    return {
        "models": get_model_config(),
        "available_models": AVAILABLE_MODELS,
    }


@router.put("/config/models")
async def update_models_config(body: ModelUpdateRequest, user: UserInfo = Depends(require_admin)):
    """更新模块的模型配置"""
    from app.services.model_config_service import update_model_config
    update_model_config(body.models)
    return {"ok": True, "models": __import__("app.services.model_config_service", fromlist=["get_model_config"]).get_model_config()}
