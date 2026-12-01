import json
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Header, Query
from fastapi.responses import StreamingResponse
from app.services.agent_service import get_task_manager
from app.schemas.auth import UserInfo
from app.auth import decode_token

logger = logging.getLogger("travel-api")


def _resolve_user(
    authorization: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None, description="JWT token（EventSource 无法发 header 时使用）"),
) -> UserInfo | None:
    """从 Authorization header 或 query parameter 解析用户"""
    # 优先从 header 解析
    if authorization:
        try:
            scheme, tok = authorization.split(" ", 1)
            if scheme.lower() == "bearer":
                payload = decode_token(tok)
                if payload:
                    return UserInfo(user_id=payload["user_id"], username=payload["username"])
        except (ValueError, KeyError):
            pass
    # 备选：从 query parameter 解析（EventSource 使用）
    if token:
        payload = decode_token(token)
        if payload:
            return UserInfo(user_id=payload["user_id"], username=payload["username"])
    return None


def _require_user_from_any(
    authorization: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> UserInfo:
    """强制要求登录（支持 header 或 query param）"""
    user = _resolve_user(authorization, token)
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


def _json_serializable(obj):
    """递归转换对象为 JSON 可序列化格式"""
    if isinstance(obj, dict):
        return {k: _json_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_serializable(v) for v in obj]
    if hasattr(obj, "dict") and callable(obj.dict):
        return _json_serializable(obj.dict())
    if hasattr(obj, "content") and not callable(obj.content):
        return str(obj.content)
    try:
        json.dumps(obj)
        return obj
    except (TypeError, ValueError):
        return str(obj)


router = APIRouter()


@router.get("/stream/{task_id}")
async def stream_progress(
    task_id: str,
    user: UserInfo = Depends(_require_user_from_any),
):
    """
    SSE 端点
    前端通过 EventSource 连接，接收 Agent 实时进度事件。
    支持 Authorization header 和 ?token= query parameter 两种鉴权方式。
    """
    task_mgr = get_task_manager()
    task = task_mgr.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    # 校验任务归属
    if task.user_id and task.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="无权访问该任务")
    queue = task.queue

    async def event_generator():
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                safe = _json_serializable(event)
                yield f"data: {json.dumps(safe, ensure_ascii=False)}\n\n"
                if event.get("type") in ("complete", "error"):
                    break
        finally:
            task_mgr.cleanup_old_tasks()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/result/{task_id}")
async def get_result(
    task_id: str,
    user: UserInfo = Depends(_require_user_from_any),
):
    """
    轮询结果接口
    用于不使用 SSE 的场景，轮询获取 Agent 执行结果。
    支持 Authorization header 和 ?token= query parameter 两种鉴权方式。
    """
    task_mgr = get_task_manager()
    task = task_mgr.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    # 校验任务归属
    if task.user_id and task.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="无权访问该任务")

    if task.error:
        return {"status": "error", "error": task.error}

    if task.result is None:
        return {"status": "running"}

    travel_plan = task.result.get("travel_plan")
    state = task.result.get("state", task.result)
    meta = task.result.get("meta") or {
        "destination": state.get("destination"),
        "origin": state.get("origin"),
        "travel_days": state.get("travel_days"),
        "budget": state.get("budget"),
        "travel_date": state.get("travel_date"),
        "query_mode": state.get("query_mode"),
        "is_complete": state.get("is_complete"),
    }

    return {
        "status": "complete",
        "travel_plan": travel_plan,
        "session_id": task.session_id,
        "meta": meta,
    }
