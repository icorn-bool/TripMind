"""
FastAPI 应用工厂
"""
from __future__ import annotations

# 必须先设置编码，再导入其他模块
import sys as _sys
if hasattr(_sys.stdout, 'reconfigure'):
    try:
        _sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
if hasattr(_sys.stderr, 'reconfigure'):
    try:
        _sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import os as _os
import logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException


class SPAStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            # StaticFiles normalizes separators to backslashes on Windows.
            url_path = path.replace("\\", "/").strip("/")
            reserved = url_path.split("/", 1)[0] in {"api", "docs", "redoc"}
            if exc.status_code == 404 and not reserved and "." not in url_path.rsplit("/", 1)[-1]:
                return await super().get_response("index.html", scope)
            raise

# 将 backend/ 和 aggentic_RAG/ 加入 sys.path
_BACKEND = Path(__file__).resolve().parent.parent  # backend/
_PROJECT = _BACKEND.parent  # aggentic_RAG/
for _p in [_BACKEND, _PROJECT]:
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

# 初始化日志
from app.logger import setup_logger
logger = setup_logger()

from app.routers import health, plan, sse, config, knowledge, auth, sessions, user_knowledge, profile, modify, feedback, admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动 + 优雅关闭"""
    logger.info("Travel Plan API 启动")
    yield
    # ---- 关闭阶段 ----
    logger.info("Travel Plan API 正在关闭...")
    from app.routers.tripmind import jobs as tripmind_jobs
    await tripmind_jobs.shutdown()
    # 关闭 MCP 连接
    try:
        from travel_agent.tools.mcp_tools import shutdown_mcp_manager
        await shutdown_mcp_manager()
        logger.info("MCP 连接已关闭")
    except Exception as e:
        logger.warning(f"MCP 关闭时出错: {e}")
    # 清理任务
    try:
        from app.services.agent_service import get_task_manager
        get_task_manager().cleanup_old_tasks(max_age_minutes=0)
        logger.info("任务队列已清理")
    except Exception as e:
        logger.warning(f"任务清理时出错: {e}")
    logger.info("Travel Plan API 已关闭")


def create_app() -> FastAPI:
    app = FastAPI(
        title="智能旅行规划 API",
        description="基于 LangGraph Agent 的智能旅行规划系统后端",
        version="0.2.0",
        lifespan=lifespan,
    )

    # GZip 压缩（响应 > 1KB 时启用）
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # CORS 配置
    cors_origins = _os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # 全局异常处理器
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception on {request.method} {request.url.path}: {exc}", exc_info=True)
        return JSONResponse(status_code=500, content={"detail": "服务器内部错误"})

    # 挂载路由
    app.include_router(health.router, prefix="/api", tags=["健康检查"])
    app.include_router(auth.router, prefix="/api/auth", tags=["认证"])
    app.include_router(plan.router, prefix="/api/plan", tags=["规划接口"])
    app.include_router(sse.router, prefix="/api/plan", tags=["SSE 推送"])
    app.include_router(config.router, prefix="/api", tags=["系统配置"])
    app.include_router(knowledge.router, prefix="/api/knowledge", tags=["系统知识库"])
    app.include_router(sessions.router, prefix="/api/sessions", tags=["会话管理"])
    app.include_router(user_knowledge.router, prefix="/api/user/knowledge", tags=["个人知识库"])
    app.include_router(profile.router, prefix="/api/profile", tags=["用户画像"])
    app.include_router(modify.router, prefix="/api/plan", tags=["修改与多方案"])
    app.include_router(feedback.router, prefix="/api/feedback", tags=["用户反馈"])
    app.include_router(admin.router, prefix="/api", tags=["管理员"])
    from app.routers import tripmind
    app.include_router(tripmind.router, prefix="/api/tripmind", tags=["TripMind V2"])

    # 生产环境: 挂载前端静态文件
    static_dir = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if static_dir.exists():
        app.mount("/", SPAStaticFiles(directory=str(static_dir), html=True), name="frontend")

    return app


app = create_app()
