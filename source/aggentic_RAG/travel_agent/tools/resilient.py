"""
弹性工具调用装饰器 — 统一处理超时、指数退避重试和优雅降级

用法:
    @resilient_tool(
        name="12306",
        category="train",
        timeout=8.0,
        max_retries=2,
        fallback_fn=my_fallback,
    )
    async def query_train(params):
        return await mcp_call("12306 Server", "get-tickets", **params)
"""
from __future__ import annotations
import asyncio
import functools
import logging
import time
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger("travel-api")

# ========== 每个工具类别的默认降级消息 ==========

DEFAULT_FALLBACKS: Dict[str, str] = {
    "train": "火车票查询暂时不可用，建议您自行查询 12306 或参考高德驾车时间评估出行耗时。",
    "weather": "天气信息暂缺，建议您关注当地气象信息。",
    "lucky_day": "黄历查询暂不可用，将跳过吉日分析。",
    "flight": "航班查询暂不可用，请参考火车或自驾方案。",
    "rag": "知识库检索暂不可用，将基于实时信息规划。",
    "hotel": "酒店搜索暂不可用，请自行核实房价与可订情况。",
    "gaode_poi": "高德地图 POI 搜索暂不可用。",
    "gaode_driving": "高德驾车路线查询暂不可用。",
    "gaode_geo": "地理编码暂不可用。",
}


def resilient_tool(
    name: str,
    category: str,
    timeout: float = 8.0,
    max_retries: int = 2,
    fallback_fn: Optional[Callable] = None,
    fallback_message: Optional[str] = None,
):
    """
    工具调用弹性装饰器

    Args:
        name: 工具名称（用于日志）
        category: 工具类别（用于查找默认降级消息）
        timeout: 单次调用超时秒数（默认 8s）
        max_retries: 最大重试次数（默认 2 次，共 3 次尝试）
        fallback_fn: 可选的降级函数，签名 async (params, state) -> dict
                     如果提供，失败时调用此函数代替返回降级消息
        fallback_message: 自定义降级消息，覆盖 DEFAULT_FALLBACKS[category]
    """
    fallback_msg = fallback_message or DEFAULT_FALLBACKS.get(category, "该服务暂时不可用。")

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(params: dict, state: dict = None, **kwargs) -> dict:
            last_error = ""
            start_total = time.time()

            for attempt in range(max_retries + 1):
                try:
                    if attempt > 0:
                        delay = 1.0 * (2 ** (attempt - 1))  # 指数退避: 1s, 2s
                        logger.info(f'{{"event": "tool_retry", "tool": "{name}", "attempt": {attempt}, "delay": {delay}}}')
                        await asyncio.sleep(delay)

                    result = await asyncio.wait_for(
                        func(params, state, **kwargs) if state else func(params, **kwargs),
                        timeout=timeout,
                    )

                    elapsed = round((time.time() - start_total) * 1000)
                    logger.info(f'{{"event": "tool_success", "tool": "{name}", "attempts": {attempt + 1}, "duration_ms": {elapsed}}}')
                    return result

                except asyncio.TimeoutError:
                    last_error = f"超时 ({timeout}s)"
                    logger.warning(f'{{"event": "tool_timeout", "tool": "{name}", "attempt": {attempt + 1}, "timeout": {timeout}}}')

                except Exception as e:
                    last_error = str(e)[:300]
                    logger.warning(f'{{"event": "tool_error", "tool": "{name}", "attempt": {attempt + 1}, "error": "{last_error}"}}')

            # 所有重试失败 → 降级
            elapsed = round((time.time() - start_total) * 1000)
            logger.warning(f'{{"event": "tool_fallback", "tool": "{name}", "category": "{category}", "duration_ms": {elapsed}, "error": "{last_error}"}}')

            if fallback_fn:
                try:
                    fallback_result = await fallback_fn(params, state) if state else await fallback_fn(params)
                    fallback_result["_degraded"] = True
                    fallback_result["_degraded_reason"] = fallback_msg
                    return fallback_result
                except Exception as fb_err:
                    logger.error(f'{{"event": "tool_fallback_failed", "tool": "{name}", "error": "{fb_err}"}}')

            return {
                "observation": fallback_msg,
                "_degraded": True,
                "_degraded_reason": fallback_msg,
                "_error": last_error,
            }

        return wrapper
    return decorator


# ========== 预定义的降级函数 ==========

async def fallback_train_to_driving(params: dict, state: dict = None) -> dict:
    """12306 失败时，自动调用高德驾车 API 估算时间"""
    try:
        from travel_agent.tools.mcp_tools import get_mcp_manager
        manager = await get_mcp_manager()

        origin = params.get("origin") or (state.get("origin", "") if state else "")
        dest = params.get("destination") or (state.get("destination", "") if state else "")

        if not origin or not dest:
            return {"observation": "无法估算驾车时间：缺少出发地或目的地"}

        # 获取经纬度
        origin_geo = await manager.call_tool("Gaode Server", "maps_geo", address=origin)
        dest_geo = await manager.call_tool("Gaode Server", "maps_geo", address=dest)

        import json
        origin_data = json.loads(origin_geo) if isinstance(origin_geo, str) else origin_geo
        dest_data = json.loads(dest_geo) if isinstance(dest_geo, str) else dest_geo

        origin_loc = ""
        dest_loc = ""
        if isinstance(origin_data, dict) and "geocodes" in origin_data:
            gc = origin_data["geocodes"]
            if gc and isinstance(gc, list):
                origin_loc = gc[0].get("location", "")
        if isinstance(dest_data, dict) and "geocodes" in dest_data:
            gc = dest_data["geocodes"]
            if gc and isinstance(gc, list):
                dest_loc = gc[0].get("location", "")

        if origin_loc and dest_loc:
            driving = await manager.call_tool(
                "Gaode Server", "maps_direction_driving",
                origin=origin_loc, destination=dest_loc,
            )
            return {
                "observation": f"火车票查询暂不可用，已为您查询驾车路线作为参考：\n{str(driving)[:500]}",
                "driving_info": str(driving),
            }
    except Exception as e:
        logger.error(f"驾车降级也失败: {e}")

    return {"observation": DEFAULT_FALLBACKS["train"]}


async def fallback_weather_skip(params: dict, state: dict = None) -> dict:
    """天气查询失败 → 跳过天气推荐"""
    return {"observation": DEFAULT_FALLBACKS["weather"]}


async def fallback_flight_suggest(params: dict, state: dict = None) -> dict:
    """航班查询失败 → 建议火车/自驾"""
    return {"observation": DEFAULT_FALLBACKS["flight"]}


async def fallback_lucky_day_skip(params: dict, state: dict = None) -> dict:
    """黄历查询失败 → 跳过"""
    return {"observation": DEFAULT_FALLBACKS["lucky_day"]}


async def fallback_rag_skip(params: dict, state: dict = None) -> dict:
    """RAG 检索失败 → 不影响主流程"""
    return {"observation": DEFAULT_FALLBACKS["rag"]}
