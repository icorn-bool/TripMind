"""
局部修改 + 多方案生成端点
"""
import os
import json
import uuid
import asyncio
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends, Header
from app.routers.auth import require_user, get_current_user
from app.schemas.auth import UserInfo
from app.schemas.plan import StreamStartResponse
from app.database import get_db
from app.services.session_history import load_session_history
from pydantic import BaseModel, Field
from typing import Optional, Tuple

router = APIRouter()
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class ModifyRequest(BaseModel):
    message: str = Field(..., min_length=1, description="修改意见，如：第三天太累了少安排一个景点")
    modify_target: str = Field(default="", description="修改目标，如 day_3  or budget")


class MultiPlanRequest(BaseModel):
    query: str = ""
    origin: Optional[str] = None
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    budget: Optional[float] = None
    notes: Optional[str] = None
    num_plans: int = Field(default=3, le=3, ge=2, description="方案数量 2-3")


def _verify_session_owner(session_id: int, user_id: int) -> None:
    db = get_db()
    try:
        row = db.execute(
            "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
    finally:
        db.close()


def _build_modify_context(session_id: int, user_id: int, body: ModifyRequest) -> Tuple[str, str, list]:
    """返回 (modify_prompt, raw_query, history_msgs)"""
    _verify_session_owner(session_id, user_id)

    db = get_db()
    try:
        row = db.execute(
            """SELECT content FROM session_messages
               WHERE session_id = ? AND role = 'assistant'
               ORDER BY created_at DESC LIMIT 1""",
            (session_id,),
        ).fetchone()
    finally:
        db.close()

    if not row:
        raise HTTPException(status_code=404, detail="未找到该会话的计划")

    existing_plan = row["content"] or ""
    message = body.message.strip()

    # 加载用户偏好以辅助修改决策
    profile_context = ""
    try:
        from app.services.profile_service import build_profile_prompt
        profile_context = build_profile_prompt(user_id)
    except Exception:
        pass

    modify_prompt = f"""你是一个旅行规划助手。用户对现有旅行方案提出了修改意见，请仅修改受影响的日行程部分。

{f"用户偏好：{profile_context}" if profile_context else ""}

现有方案：
{existing_plan[:8000]}

用户修改意见：{message}
修改目标：{body.modify_target or '自动检测'}

请只返回修改后的完整方案，保持原方案其他部分不变。在文首用一两句话说明本次修改了哪些内容。"""

    history_msgs = load_session_history(session_id, user_id)
    raw_query = f"[修改] {message}"
    return modify_prompt, raw_query, history_msgs


@router.post("/modify/stream", response_model=StreamStartResponse)
async def modify_plan_stream(session_id: int, body: ModifyRequest,
                             user: UserInfo = Depends(require_user)):
    """流式修改：立即返回 task_id，前端通过 SSE 接收进度与结果"""
    modify_prompt, raw_query, history_msgs = _build_modify_context(
        session_id, user.user_id, body
    )

    from app.services.agent_service import get_task_manager
    task_mgr = get_task_manager()
    task_id = await task_mgr.start_plan(
        modify_prompt,
        user_id=user.user_id,
        session_id=session_id,
        history=history_msgs,
        raw_query=raw_query,
    )
    return StreamStartResponse(
        task_id=task_id,
        session_id=session_id,
        status="started",
        message="正在根据您的意见修改方案…",
    )


@router.post("/modify")
async def modify_plan(session_id: int, body: ModifyRequest,
                      user: UserInfo = Depends(require_user)):
    """同步修改（兼容旧客户端，耗时长）"""
    modify_prompt, raw_query, history_msgs = _build_modify_context(
        session_id, user.user_id, body
    )

    from app.services.agent_service import get_task_manager
    task_mgr = get_task_manager()
    task_id = await task_mgr.start_plan(
        modify_prompt,
        user_id=user.user_id,
        session_id=session_id,
        history=history_msgs,
        raw_query=raw_query,
    )
    task = task_mgr.get_task(task_id)
    if not task or not task.task:
        raise HTTPException(status_code=500, detail="无法启动修改任务")

    try:
        await task.task
    except Exception as e:
        import logging
        logging.getLogger("travel-api").error(f"Modify execution failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")

    if task.error:
        raise HTTPException(status_code=500, detail=task.error)

    result = task.result or {}
    travel_plan = result.get("travel_plan") or ""

    return {"success": True, "travel_plan": travel_plan, "session_id": session_id}


@router.post("/multi-plan")
async def multi_plan(body: MultiPlanRequest):
    """
    多方案对比生成
    当需求宽泛时，生成 2-3 个差异化方案
    """
    from app.schemas.plan import PlanRequest
    from app.services.agent_service import get_task_manager, build_prefill

    pr = PlanRequest(
        origin=body.origin, destination=body.destination,
        start_date=body.start_date, end_date=body.end_date,
        budget=body.budget, notes=body.notes,
    )
    base_query = pr.build_query() or body.query
    if not base_query:
        raise HTTPException(status_code=400, detail="请提供目的地或查询")

    styles = ["经济实惠游", "舒适品质游", "网红打卡游"]
    plans = []
    task_mgr = get_task_manager()

    for i in range(min(body.num_plans, len(styles))):
        style_query = f"{base_query}，偏好风格：{styles[i]}。请生成一个{styles[i]}方案，与其它方案差异化。"
        prefill = build_prefill(pr.origin, pr.destination, pr.start_date, pr.end_date, pr.budget, pr.notes)
        prefill["preferences"] = (prefill.get("preferences") or []) + [styles[i]]

        task_id = await task_mgr.start_plan(style_query, prefill=prefill)
        task = task_mgr.get_task(task_id)
        if not task or not task.task:
            plans.append({"style": styles[i], "error": "无法启动任务"})
            continue
        try:
            await task.task
        except Exception as e:
            plans.append({"style": styles[i], "error": str(e)})
            continue

        if task.error:
            plans.append({"style": styles[i], "error": task.error})
            continue

        result = task.result or {}
        plans.append({
            "style": styles[i],
            "travel_plan": result.get("travel_plan") or "",
            "meta": {
                "destination": (pr.destination or ""),
                "travel_days": prefill.get("travel_days") or 0,
                "budget": prefill.get("budget") or 0,
            },
        })

    return {"success": True, "plans": plans}


@router.post("/multi-plan/stream", response_model=StreamStartResponse)
async def multi_plan_stream(body: MultiPlanRequest,
                            authorization: Optional[str] = Header(default=None)):
    """多方案并行生成 — SSE 流式推送每个方案的进度与结果"""
    from app.schemas.plan import PlanRequest
    from app.services.agent_service import get_task_manager, build_prefill, AgentTask

    user = get_current_user(authorization)
    user_id = user.user_id if user else None

    pr = PlanRequest(
        origin=body.origin, destination=body.destination,
        start_date=body.start_date, end_date=body.end_date,
        budget=body.budget, notes=body.notes,
    )
    base_query = pr.build_query() or body.query
    if not base_query:
        raise HTTPException(status_code=400, detail="请提供目的地或查询")

    styles = ["经济实惠游", "舒适品质游", "网红打卡游"][:body.num_plans]

    # 创建一个总任务，用于 SSE 推送
    task_mgr = get_task_manager()
    task_id = str(uuid.uuid4())
    queue = asyncio.Queue()
    parent_task = AgentTask(
        task_id=task_id, query=base_query, raw_query=base_query,
        user_id=user_id, queue=queue,
    )
    task_mgr._tasks[task_id] = parent_task

    async def _run_multi():
        try:
            # 推送开始事件
            await queue.put({
                "type": "multi_plan_start",
                "styles": styles,
                "timestamp": datetime.now().isoformat(),
            })

            # 并行生成所有方案
            async def _gen_one(idx, style):
                plan_id = f"plan_{idx}"
                await queue.put({
                    "type": "plan_start",
                    "plan_id": plan_id,
                    "plan_name": style,
                    "style_tags": [style],
                    "timestamp": datetime.now().isoformat(),
                })

                style_query = f"{base_query}，偏好风格：{style}。请生成一个{style}方案，与其它方案差异化。"
                pf = build_prefill(pr.origin, pr.destination, pr.start_date, pr.end_date, pr.budget, pr.notes)
                pf["preferences"] = (pf.get("preferences") or []) + [style]

                sub_id = await task_mgr.start_plan(
                    style_query, prefill=pf, user_id=user_id, skip_profile=True,
                )
                sub_task = task_mgr.get_task(sub_id)

                # 等待子任务完成
                if sub_task and sub_task.task:
                    await sub_task.task

                result = sub_task.result if sub_task else {}
                travel_plan = (result or {}).get("travel_plan", "")
                error = sub_task.error if sub_task else "任务失败"

                if error:
                    await queue.put({
                        "type": "plan_error",
                        "plan_id": plan_id,
                        "plan_name": style,
                        "error": error,
                        "timestamp": datetime.now().isoformat(),
                    })
                else:
                    await queue.put({
                        "type": "plan_result",
                        "plan_id": plan_id,
                        "plan_name": style,
                        "travel_plan": travel_plan,
                        "meta": {
                            "destination": pr.destination or "",
                            "travel_days": pf.get("travel_days") or 0,
                            "budget": pf.get("budget") or 0,
                        },
                        "timestamp": datetime.now().isoformat(),
                    })

                return {"style": style, "plan_id": plan_id, "travel_plan": travel_plan, "error": error}

            # 并行执行
            results = await asyncio.gather(
                *[_gen_one(i, s) for i, s in enumerate(styles)],
                return_exceptions=True,
            )

            await queue.put({
                "type": "plans_complete",
                "plans": [r for r in results if isinstance(r, dict)],
                "timestamp": datetime.now().isoformat(),
            })
        except Exception as e:
            await queue.put({"type": "error", "error": str(e)})
        finally:
            await queue.put(None)

    parent_task.task = asyncio.create_task(_run_multi())
    return StreamStartResponse(task_id=task_id, message="多方案并行生成中...")


class GeoEnrichRequest(BaseModel):
    """地理编码增强请求"""
    places: list[str] = Field(..., description="景点/地名列表")
    city: str = Field(default="", description="城市名（用于提高地理编码精度）")


@router.post("/geo/enrich")
async def geo_enrich(body: GeoEnrichRequest):
    """批量地理编码 — 将地名转换为经纬度坐标（MCP 优先，REST API 兜底）"""
    import logging
    logger = logging.getLogger("travel-api")

    async def _geocode_via_mcp(query: str) -> tuple[float, float] | None:
        """通过 MCP 高德服务地理编码"""
        try:
            from travel_agent.tools.mcp_tools import get_mcp_manager
            manager = await get_mcp_manager()
            raw = await manager.call_tool("Gaode Server", "maps_geo", address=query)
            import json as _json
            data = _json.loads(raw) if isinstance(raw, str) else raw
            loc = ""
            if isinstance(data, dict):
                if "geocodes" in data and data["geocodes"]:
                    loc = data["geocodes"][0].get("location", "")
                elif "location" in data:
                    loc = data["location"]
            if loc and "," in loc:
                lng, lat = loc.split(",")
                return float(lng), float(lat)
        except Exception as e:
            logger.debug(f"[geo] MCP 编码失败: {query} -> {e}")
        return None

    async def _geocode_via_rest(query: str) -> tuple[float, float] | None:
        """通过高德 REST API 直接地理编码（兜底）"""
        try:
            import httpx
            api_key = os.environ.get("AMAP_WEB_SERVICE_KEY") or os.environ.get("GAODE_REST_KEY", "")
            if not api_key:
                # 尝试从 MCP 配置读取 key
                try:
                    config_path = os.environ.get("MCP_CONFIG_PATH", "travel_agent/config/servers_config.json")
                    if not os.path.isabs(config_path):
                        config_path = str(PROJECT_ROOT / config_path)
                    with open(config_path, "r") as f:
                        cfg = json.load(f)
                    for srv in cfg.get("mcp_servers", []):
                        if srv.get("name") == "Gaode Server":
                            url = srv.get("url", "")
                            # 从 URL 中提取 key（如 https://xxx/modelscope/gaode?key=xxx）
                            if "key=" in url:
                                api_key = url.split("key=")[-1].split("&")[0]
                            break
                except Exception:
                    pass
            if not api_key:
                return None
            async with httpx.AsyncClient(verify=True, timeout=5.0) as client:
                resp = await client.get(
                    "https://restapi.amap.com/v3/geocode/geo",
                    params={"address": query, "key": api_key, "output": "JSON"},
                )
                data = resp.json()
                if data.get("geocodes"):
                    loc = data["geocodes"][0].get("location", "")
                    if loc and "," in loc:
                        lng, lat = loc.split(",")
                        return float(lng), float(lat)
        except Exception as e:
            logger.debug(f"[geo] REST 编码失败: {query} -> {e}")
        return None

    try:
        results = []
        for place in body.places:
            query = f"{body.city} {place}" if body.city else place
            # 先试 MCP，失败则用 REST API
            coords = await _geocode_via_mcp(query)
            if coords is None:
                coords = await _geocode_via_rest(query)
            if coords:
                results.append({"name": place, "longitude": coords[0], "latitude": coords[1]})
            else:
                results.append({"name": place, "longitude": None, "latitude": None})
        return {"success": True, "points": results}
    except Exception as e:
        logger.error(f"[geo] 地理编码服务异常: {e}")
        return {"success": False, "error": str(e), "points": []}
