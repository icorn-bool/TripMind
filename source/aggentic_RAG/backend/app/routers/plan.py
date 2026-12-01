from fastapi import APIRouter, HTTPException, Depends, Header
from typing import Optional
from pydantic import BaseModel, Field
from app.schemas.plan import PlanRequest, PlanResponse, StreamStartResponse
from app.services.agent_service import get_task_manager, build_prefill
from app.services.session_history import resolve_history
from app.routers.auth import get_current_user


class ClarifyRequest(BaseModel):
    """用户对 Agent 澄清问题的回复"""
    task_id: str = Field(..., description="原始任务 ID（来自 clarification SSE 事件）")
    answer: str = Field(..., min_length=1, max_length=2000, description="用户的补充信息")
    session_id: Optional[int] = Field(default=None, description="会话 ID")

router = APIRouter()


def _build_meta(state: dict, body: PlanRequest) -> dict:
    return {
        "destination": state.get("destination") or body.destination or "",
        "origin": state.get("origin") or body.origin or "",
        "travel_days": state.get("travel_days") or 0,
        "budget": state.get("budget") or body.budget or 0,
        "travel_date": state.get("travel_date") or body.start_date or "",
        "end_date": body.end_date or "",
        "query_mode": state.get("query_mode"),
        "is_complete": state.get("is_complete"),
    }


def _resolve_session(db, user_id: int, session_id: int | None, title_hint: str) -> int:
    """解析或创建会话，返回 session_id。若传入 session_id 则必须属于当前用户。"""
    if session_id:
        row = db.execute(
            "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        db.execute(
            "UPDATE sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (session_id,),
        )
        db.commit()
        return session_id
    cur = db.execute(
        "INSERT INTO sessions (user_id, title) VALUES (?, ?)",
        (user_id, (title_hint or "新规划") + " 规划"),
    )
    db.commit()
    return cur.lastrowid


@router.post("", response_model=PlanResponse)
async def create_plan(body: PlanRequest,
                      authorization: Optional[str] = Header(default=None)):
    query = body.build_query()
    if not query:
        raise HTTPException(status_code=400, detail="请填写至少一个目的地或查询描述")

    # 安全护栏：输入检测
    from app.services.guardrails import check_input, sanitize_input
    is_safe, reason = check_input(query)
    if not is_safe:
        raise HTTPException(status_code=400, detail=reason)
    query = sanitize_input(query)

    user = get_current_user(authorization)
    user_id = user.user_id if user else None
    prefill = build_prefill(
        origin=body.origin, destination=body.destination,
        start_date=body.start_date, end_date=body.end_date,
        budget=body.budget, notes=body.notes,
    )

    # 创建/解析会话
    session_id = None
    if user_id:
        from app.database import get_db as _get_db
        db = _get_db()
        session_id = _resolve_session(db, user_id, body.session_id,
                                       body.destination or "")
        db.close()

    history = resolve_history(session_id, user_id, body.history)

    task_mgr = get_task_manager()
    task_id = await task_mgr.start_plan(
        query,
        prefill=prefill,
        user_id=user_id,
        session_id=session_id,
        history=history,
        raw_query=query,
    )
    task = task_mgr.get_task(task_id)
    try:
        await task.task
    except Exception as e:
        import logging
        logging.getLogger("travel-api").error(f"Plan execution failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")
    if task.error:
        raise HTTPException(status_code=500, detail=task.error)

    result = task.result or {}
    travel_plan = result.get("travel_plan") or ""
    state = result.get("state", result)
    meta = _build_meta(state, body)

    return PlanResponse(
        success=True,
        travel_plan=travel_plan,
        meta={**meta, "session_id": session_id},
    )


@router.post("/stream", response_model=StreamStartResponse)
async def create_plan_stream(body: PlanRequest,
                             authorization: Optional[str] = Header(default=None)):
    query = body.build_query()
    if not query:
        raise HTTPException(status_code=400, detail="请填写至少一个目的地或查询描述")

    # 安全护栏：输入检测
    from app.services.guardrails import check_input, sanitize_input
    is_safe, reason = check_input(query)
    if not is_safe:
        raise HTTPException(status_code=400, detail=reason)
    query = sanitize_input(query)

    user = get_current_user(authorization)
    user_id = user.user_id if user else None
    prefill = build_prefill(
        origin=body.origin, destination=body.destination,
        start_date=body.start_date, end_date=body.end_date,
        budget=body.budget, notes=body.notes,
    )

    # 创建/解析会话（校验归属，更新已有会话时间）
    session_id = None
    if user_id:
        from app.database import get_db as _get_db
        db = _get_db()
        session_id = _resolve_session(
            db, user_id, body.session_id, body.destination or body.query[:20] or ""
        )
        db.close()

    history = resolve_history(session_id, user_id, body.history)

    task_mgr = get_task_manager()
    task_id = await task_mgr.start_plan(
        query,
        prefill=prefill,
        user_id=user_id,
        session_id=session_id,
        history=history,
        raw_query=query,
        skip_profile=body.skip_profile or False,
        skip_rag=body.skip_rag or False,
    )
    return StreamStartResponse(task_id=task_id, session_id=session_id)


@router.post("/clarify", response_model=StreamStartResponse)
async def handle_clarification(body: ClarifyRequest,
                               authorization: Optional[str] = Header(default=None)):
    """处理用户对澄清问题的回复，重新启动规划"""
    user = get_current_user(authorization)
    user_id = user.user_id if user else None

    task_mgr = get_task_manager()
    original_task = task_mgr.get_task(body.task_id)

    if original_task is None:
        raise HTTPException(status_code=404, detail="原始任务已过期或不存在")

    # 合并原始查询 + 用户补充信息
    original_query = original_task.raw_query or original_task.query
    combined_query = original_query + "\n\n用户补充信息：" + body.answer

    # 构建包含澄清交互的历史
    session_id = body.session_id or original_task.session_id
    history = list(original_task.history or [])
    history.append({"role": "user", "content": original_query})
    history.append({"role": "assistant", "content": "需要补充信息，请提供：目的地、出发地等关键信息。"})
    history.append({"role": "user", "content": body.answer})

    # 清理原始任务
    original_task.result = {"status": "replaced_by_clarify"}

    # 启动新规划
    new_task_id = await task_mgr.start_plan(
        combined_query,
        prefill=original_task.prefill,
        user_id=user_id,
        session_id=session_id,
        history=history,
        raw_query=body.answer,
        skip_profile=True,  # 已包含 profile
    )

    return StreamStartResponse(
        task_id=new_task_id,
        session_id=session_id,
        status="started",
        message="正在根据您的补充信息重新规划...",
    )
