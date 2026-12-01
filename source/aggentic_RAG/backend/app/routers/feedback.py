"""用户反馈接口"""
from fastapi import APIRouter, HTTPException, Depends
from app.schemas.feedback import FeedbackRequest, FeedbackResponse
from app.routers.auth import require_user
from app.schemas.auth import UserInfo
from app.database import get_db

router = APIRouter()


@router.post("", response_model=FeedbackResponse)
async def submit_feedback(body: FeedbackRequest, user: UserInfo = Depends(require_user)):
    """提交或更新反馈（同一 session + user 只保留一条）"""
    db = get_db()
    try:
        # 验证 session 归属
        session = db.execute(
            "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
            (body.session_id, user.user_id),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")

        # Upsert: 查询已有反馈
        existing = db.execute(
            "SELECT id FROM plan_feedback WHERE session_id = ? AND user_id = ?",
            (body.session_id, user.user_id),
        ).fetchone()

        if existing:
            db.execute(
                "UPDATE plan_feedback SET rating = ?, comment = ? WHERE id = ?",
                (body.rating, body.comment or "", existing["id"]),
            )
            feedback_id = existing["id"]
        else:
            cur = db.execute(
                "INSERT INTO plan_feedback (session_id, user_id, rating, comment) VALUES (?, ?, ?, ?)",
                (body.session_id, user.user_id, body.rating, body.comment or ""),
            )
            feedback_id = cur.lastrowid

        db.commit()
        return FeedbackResponse(
            id=feedback_id,
            session_id=body.session_id,
            rating=body.rating,
            comment=body.comment or "",
        )
    finally:
        db.close()


@router.get("/{session_id}", response_model=FeedbackResponse | None)
async def get_feedback(session_id: int, user: UserInfo = Depends(require_user)):
    """获取当前用户对该 session 的反馈"""
    db = get_db()
    try:
        row = db.execute(
            "SELECT id, session_id, rating, comment FROM plan_feedback WHERE session_id = ? AND user_id = ?",
            (session_id, user.user_id),
        ).fetchone()
        if row is None:
            return None
        return FeedbackResponse(
            id=row["id"],
            session_id=row["session_id"],
            rating=row["rating"],
            comment=row["comment"],
        )
    finally:
        db.close()
