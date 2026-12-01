"""健康检查端点"""
from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health():
    """深度健康检查：验证数据库和 MCP 连接状态"""
    checks = {}

    # 数据库连通性
    try:
        from app.database import get_db
        db = get_db()
        db.execute("SELECT 1")
        db.close()
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"

    # MCP 服务可用性
    try:
        from travel_agent.tools.mcp_tools import _mcp_manager
        if _mcp_manager and _mcp_manager.mcp_servers:
            checks["mcp"] = f"{len(_mcp_manager.mcp_servers)} servers"
        else:
            checks["mcp"] = "not initialized"
    except Exception:
        checks["mcp"] = "unavailable"

    # API Key 配置
    try:
        from travel_agent.config.settings import LLM_API_KEY, LLM_PROVIDER, EMBEDDING_PROVIDER
        checks["api_key"] = "configured" if LLM_API_KEY else "missing"
        checks["llm_provider"] = LLM_PROVIDER
        checks["embedding_provider"] = EMBEDDING_PROVIDER
    except Exception:
        checks["api_key"] = "unknown"

    overall = "ok" if checks.get("database") == "ok" else "degraded"

    return {
        "status": overall,
        "checks": checks,
        "version": "0.2.0",
    }


@router.get("/health/trace")
async def health_trace():
    """验证 LangFuse 追踪是否生效，返回最近一条 trace ID"""
    try:
        from travel_agent.tools.tracing import get_langfuse
        lf = get_langfuse()
        if lf is None:
            return {
                "status": "not_configured",
                "message": "LangFuse 未配置（LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY 为空）",
            }

        # 尝试获取最近的 trace 列表
        try:
            traces = lf.fetch_traces(limit=1)
            if traces and traces.data:
                latest = traces.data[0]
                return {
                    "status": "ok",
                    "latest_trace_id": latest.id,
                    "trace_name": getattr(latest, "name", None),
                    "timestamp": str(getattr(latest, "timestamp", "")),
                    "langfuse_host": lf.client._client_wrapper._base_url if hasattr(lf, 'client') else "unknown",
                }
            return {
                "status": "ok",
                "message": "LangFuse 已连接，但暂无 trace 数据。请先执行一次旅行规划。",
            }
        except Exception as fetch_err:
            return {
                "status": "connected_but_fetch_failed",
                "message": f"LangFuse 客户端已初始化，但获取 trace 失败: {fetch_err}",
            }
    except Exception as e:
        return {
            "status": "error",
            "message": f"LangFuse 检查失败: {e}",
        }
