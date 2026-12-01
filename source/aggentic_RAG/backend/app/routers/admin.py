"""
管理员仪表盘 API — 成本追踪、安全日志、系统统计
"""
from fastapi import APIRouter, HTTPException, Depends
from app.routers.auth import require_admin
from app.schemas.auth import UserInfo
from app.database import get_db

router = APIRouter()


@router.get("/admin/dashboard")
async def get_dashboard(user: UserInfo = Depends(require_admin)):
    """管理员仪表盘 — 汇总数据"""
    db = get_db()
    try:
        # 成本统计
        cost_stats = db.execute("""
            SELECT
                COALESCE(SUM(cost), 0) as total_cost,
                COALESCE(SUM(prompt_tokens), 0) as total_prompt_tokens,
                COALESCE(SUM(completion_tokens), 0) as total_completion_tokens,
                COUNT(*) as total_calls
            FROM llm_costs
        """).fetchone()

        # 按模型分组的费用
        model_costs = db.execute("""
            SELECT model_name,
                   COUNT(*) as calls,
                   SUM(cost) as total_cost,
                   SUM(prompt_tokens) as prompt_tokens,
                   SUM(completion_tokens) as completion_tokens
            FROM llm_costs
            GROUP BY model_name
            ORDER BY total_cost DESC
        """).fetchall()

        # 按模块分组的费用
        module_costs = db.execute("""
            SELECT module,
                   COUNT(*) as calls,
                   SUM(cost) as total_cost
            FROM llm_costs
            WHERE module != ''
            GROUP BY module
            ORDER BY total_cost DESC
        """).fetchall()

        # 最近 10 次调用
        recent_calls = db.execute("""
            SELECT model_name, prompt_tokens, completion_tokens, cost, module, created_at
            FROM llm_costs
            ORDER BY created_at DESC LIMIT 10
        """).fetchall()

        # 每日费用趋势（最近 7 天）
        daily_costs = db.execute("""
            SELECT DATE(created_at) as day, SUM(cost) as cost, COUNT(*) as calls
            FROM llm_costs
            WHERE created_at >= datetime('now', '-7 days')
            GROUP BY DATE(created_at)
            ORDER BY day
        """).fetchall()

        # 安全日志统计
        safety_stats = db.execute("""
            SELECT event_type, COUNT(*) as count
            FROM safety_logs
            GROUP BY event_type
        """).fetchall()

        # 最近安全事件
        recent_safety = db.execute("""
            SELECT event_type, content, action, created_at
            FROM safety_logs
            ORDER BY created_at DESC LIMIT 10
        """).fetchall()

        # 用户统计
        user_count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        session_count = db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        message_count = db.execute("SELECT COUNT(*) FROM session_messages").fetchone()[0]
        plan_count = db.execute("SELECT COUNT(*) FROM plans").fetchone()[0]

        return {
            "cost": {
                "total_cost": round(cost_stats[0], 4),
                "total_prompt_tokens": cost_stats[1],
                "total_completion_tokens": cost_stats[2],
                "total_calls": cost_stats[3],
            },
            "model_costs": [
                {"model": r[0], "calls": r[1], "cost": round(r[2], 4),
                 "prompt_tokens": r[3], "completion_tokens": r[4]}
                for r in model_costs
            ],
            "module_costs": [
                {"module": r[0], "calls": r[1], "cost": round(r[2], 4)}
                for r in module_costs
            ],
            "recent_calls": [
                {"model": r[0], "prompt_tokens": r[1], "completion_tokens": r[2],
                 "cost": round(r[3], 6), "module": r[4], "time": r[5]}
                for r in recent_calls
            ],
            "daily_costs": [
                {"day": r[0], "cost": round(r[1], 4), "calls": r[2]}
                for r in daily_costs
            ],
            "safety": {
                "by_type": [{"type": r[0], "count": r[1]} for r in safety_stats],
                "recent": [
                    {"type": r[0], "content": (r[1] or "")[:100], "action": r[2], "time": r[3]}
                    for r in recent_safety
                ],
            },
            "stats": {
                "users": user_count,
                "sessions": session_count,
                "messages": message_count,
                "plans": plan_count,
            },
        }
    finally:
        db.close()


@router.get("/admin/rag-stats")
async def get_rag_stats(user: UserInfo = Depends(require_admin)):
    """RAG 知识库统计"""
    try:
        from travel_agent.tools.rag_tool import get_rag_instance
        rag = get_rag_instance()
        stats = rag.get_stats()
        return {
            "total_chunks": stats.get("total", 0),
            "sources": stats.get("sources", []),
            "source_count": len(stats.get("sources", [])),
        }
    except Exception as e:
        return {"total_chunks": 0, "sources": [], "source_count": 0, "error": str(e)}
