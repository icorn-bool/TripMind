"""会话历史消息加载 — 供规划与修改接口复用"""
from __future__ import annotations

from app.database import get_db


def load_session_history(session_id: int, user_id: int, limit: int = 20) -> list[dict]:
    """
    加载指定会话的消息历史（校验归属）。
    返回 [{role, content}, ...]，按时间正序。
    """
    db = get_db()
    try:
        row = db.execute(
            "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        if not row:
            return []

        rows = db.execute(
            """SELECT role, content FROM session_messages
               WHERE session_id = ? ORDER BY created_at ASC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"] or ""} for r in rows]
    finally:
        db.close()


def resolve_history(
    session_id: int | None,
    user_id: int | None,
    history: list | None,
) -> list | None:
    """若未传 history 但提供了 session_id，则从数据库加载。"""
    if history:
        return history
    if session_id and user_id:
        loaded = load_session_history(session_id, user_id)
        return loaded if loaded else None
    return None
