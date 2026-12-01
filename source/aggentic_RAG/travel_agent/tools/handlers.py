"""
工具处理函数 — 从 action_node 的 if/elif 链中提取

每个 handler 的签名: async (params: dict, state: dict) -> dict
返回值遵循 action_node 的约定，包含 current_observation / action_history 等字段。

集成 resilient_tool 装饰器（超时 + 指数退避 + 降级）和 LangFuse 追踪。
"""
import asyncio
import logging
from typing import Dict, Any

from travel_agent.tools.resilient import (
    resilient_tool,
    fallback_train_to_driving,
    fallback_weather_skip,
    fallback_flight_suggest,
    fallback_lucky_day_skip,
    fallback_rag_skip,
)
from travel_agent.tools.tracing import trace_tool_call

logger = logging.getLogger("travel-api")


# ====================== final_answer ======================

async def handle_final_answer(params: dict, state: dict) -> dict:
    """信号：信息已充分，准备生成最终答案"""
    logger.info("[handler] final_answer -> 结束循环")
    return {
        "current_observation": "信息充分，准备生成答案",
        "is_complete": True,
        "should_continue": False,
    }


# ====================== rag_search ======================

@resilient_tool(
    name="rag_search",
    category="rag",
    timeout=15.0,
    max_retries=1,
    fallback_fn=fallback_rag_skip,
)
async def handle_rag_search(params: dict, state: dict) -> dict:
    """RAG 知识库检索（系统 + 个人知识库）"""
    if state.get("skip_rag"):
        observation = "用户选择跳过知识库检索，仅使用实时工具数据"
        logger.info("[handler] rag_search 跳过（skip_rag=True）")
        return {
            "rag_results": observation,
            "current_observation": observation,
            "action_history": [state.get("current_action", {})],
        }

    from travel_agent.tools.rag_tool import search_unified

    async with trace_tool_call("rag_search", params, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        query = params.get("query", "")
        k = params.get("k", 3)
        uid = state.get("user_id")
        result = await search_unified(query, k=k, user_id=uid)
        span["output"] = str(result)[:500]

    observation = f"RAG检索结果: {result}"
    return {
        "rag_results": result,
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== train_query ======================

@resilient_tool(
    name="train_query",
    category="train",
    timeout=20.0,
    max_retries=2,
    fallback_fn=fallback_train_to_driving,
)
async def handle_train_query(params: dict, state: dict) -> dict:
    """12306 火车票查询 + 自驾路线（含 segment 回填）"""
    from travel_agent.graph.nodes import train_query_node

    origin = params.get("origin")
    dest = params.get("destination")
    date = params.get("date")

    origin_state = state.get("origin", "")
    dest_state = state.get("destination", "")
    date_state = state.get("travel_date", "")

    # segment 回填
    seg_idx = state.get("current_action", {}).get("segment")
    if (not origin or not dest or not date) and seg_idx is not None:
        segs = state.get("travel_segments", []) or []
        if 0 <= seg_idx < len(segs):
            seg = segs[seg_idx]
            origin = origin or seg.get("origin")
            dest = dest or seg.get("destination")
            date = date or seg.get("date_start")
            logger.info(f"[handler] train_query segment[{seg_idx}] 回填: {origin}->{dest} {date}")

    temp_state = {
        "origin": origin or origin_state,
        "destination": dest or dest_state,
        "travel_date": date or date_state,
    }

    async with trace_tool_call("train_query", temp_state, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await train_query_node(temp_state)
        span["output"] = str(result.get("train_info", ""))[:500]

    train_info = result.get("train_info", {})
    driving_info = result.get("driving_info")
    observation = f"火车票查询结果: {str(train_info)[:500]}"
    if driving_info:
        observation += f"\n自驾路线: {str(driving_info)[:200]}"

    return {
        "train_info": train_info,
        "driving_info": driving_info,
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== gaode_weather ======================

@resilient_tool(
    name="gaode_weather",
    category="weather",
    timeout=8.0,
    max_retries=2,
    fallback_fn=fallback_weather_skip,
)
async def handle_gaode_weather(params: dict, state: dict) -> dict:
    """高德天气预报查询（含 segment 回填）"""
    from travel_agent.graph.nodes import weather_query_node

    city = params.get("city") or state.get("destination", "")

    seg_idx = state.get("current_action", {}).get("segment")
    if not params.get("city") and seg_idx is not None:
        segs = state.get("travel_segments", []) or []
        if 0 <= seg_idx < len(segs):
            city = segs[seg_idx].get("destination", city)
            logger.info(f"[handler] weather segment[{seg_idx}] 回填 city={city}")

    temp_state = {
        "destination": city,
        "travel_days": state.get("travel_days", 1),
        "travel_date": state.get("travel_date", ""),
    }

    async with trace_tool_call("gaode_weather", {"city": city}, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await weather_query_node(temp_state)
        span["output"] = str(result.get("weather_info", ""))[:300]

    weather_info = result.get("weather_info", {})
    observation = f"天气查询结果: {str(weather_info)[:300]}"

    return {
        "weather_info": weather_info,
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== gaode_hotel_search ======================

@resilient_tool(
    name="gaode_hotel_search",
    category="hotel",
    timeout=8.0,
    max_retries=2,
)
async def handle_gaode_hotel_search(params: dict, state: dict) -> dict:
    """高德酒店搜索（含 segment 回填）"""
    from travel_agent.tools.mcp_tools import get_mcp_manager

    manager = await get_mcp_manager()
    params = dict(params)

    seg_idx = state.get("current_action", {}).get("segment")
    if seg_idx is not None and (not params.get("city") or not params.get("keywords")):
        segs = state.get("travel_segments", []) or []
        if 0 <= seg_idx < len(segs):
            city = params.get("city") or segs[seg_idx].get("destination")
            keywords = params.get("keywords") or f"{city} 酒店"
            params["city"] = city
            params["keywords"] = keywords
            logger.info(f"[handler] hotel segment[{seg_idx}] 回填 city={city}")

    async with trace_tool_call("gaode_hotel_search", params, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await manager.call_tool("Gaode Server", "maps_text_search", **params)
        span["output"] = str(result)[:500]

    observation = f"酒店搜索结果: {str(result)[:500]}"
    return {
        "hotel_info": str(result),
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== lucky_day ======================

@resilient_tool(
    name="lucky_day",
    category="lucky_day",
    timeout=8.0,
    max_retries=2,
    fallback_fn=fallback_lucky_day_skip,
)
async def handle_lucky_day(params: dict, state: dict) -> dict:
    """八字黄历查询"""
    from travel_agent.graph.nodes import lucky_day_query_node

    temp_state = {
        "travel_date": params.get("date", state.get("travel_date", "")),
    }

    async with trace_tool_call("lucky_day", params, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await lucky_day_query_node(temp_state)
        span["output"] = str(result.get("lucky_day_info", ""))[:300]

    lucky_day_info = result.get("lucky_day_info")
    observation = f"黄历查询结果: {str(lucky_day_info)[:300]}" if lucky_day_info else "黄历查询完成"

    return {
        "lucky_day_info": lucky_day_info,
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== flight_query ======================

_CITY_TO_AIRPORT = {
    "上海": "SHA", "北京": "PEK", "广州": "CAN", "深圳": "SZX",
    "成都": "CTU", "杭州": "HGH", "重庆": "CKG", "西安": "XIY",
    "武汉": "WUH", "南京": "NKG", "青岛": "TAO", "大连": "DLC",
    "天津": "TSN", "厦门": "XMN", "福州": "FOC", "昆明": "KMG",
    "长沙": "CSX", "济南": "TNA", "郑州": "CGO", "沈阳": "SHE",
    "哈尔滨": "HRB", "长春": "CGQ", "南昌": "KHN", "拉萨": "LXA",
    "乌鲁木齐": "URC", "海口": "HAK", "三亚": "SYX", "贵阳": "KWE",
    "银川": "INC", "兰州": "LHW", "太原": "TYN", "石家庄": "SJW",
    "苏州": "SZV", "无锡": "WUX", "宁波": "NGB", "温州": "WNZ",
    "南通": "NTG", "大理": "DLU", "丽江": "LJG", "威海": "WEH",
    "烟台": "YNT", "南宁": "NNG", "桂林": "KWL", "扬州": "YTY",
}


@resilient_tool(
    name="flight_query",
    category="flight",
    timeout=8.0,
    max_retries=2,
    fallback_fn=fallback_flight_suggest,
)
async def handle_flight_query(params: dict, state: dict) -> dict:
    """航班查询（含城市→IATA 转换 + segment 回填）"""
    from travel_agent.tools.mcp_tools import get_mcp_manager

    manager = await get_mcp_manager()

    dep = params.get("dep") or params.get("origin", "")
    arr = params.get("arr") or params.get("destination", "")
    date = params.get("date", "")

    seg_idx = state.get("current_action", {}).get("segment")
    if (not dep or not arr or not date) and seg_idx is not None:
        segs = state.get("travel_segments", []) or []
        if 0 <= seg_idx < len(segs):
            seg = segs[seg_idx]
            dep = dep or seg.get("origin", dep)
            arr = arr or seg.get("destination", arr)
            date = date or seg.get("date_start", date)
            logger.info(f"[handler] flight segment[{seg_idx}] 回填: {dep}->{arr} {date}")

    if dep in _CITY_TO_AIRPORT:
        dep = _CITY_TO_AIRPORT[dep]
    if arr in _CITY_TO_AIRPORT:
        arr = _CITY_TO_AIRPORT[arr]

    if len(dep) != 3 or len(arr) != 3:
        observation = f"航班查询失败：出发地({dep})或目的地({arr})不是有效的机场三字码，请使用火车/自驾方案。"
        return {
            "flight_info": {"error": observation},
            "current_observation": observation,
            "action_history": [state.get("current_action", {})],
        }

    async with trace_tool_call("flight_query", {"dep": dep, "arr": arr, "date": date}, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await manager.call_tool("flight Server", "searchFlightsByDepArr", dep=dep, arr=arr, date=date)
        span["output"] = str(result)[:500]

    observation = f"航班查询结果: {str(result)[:500]}"
    return {
        "flight_info": str(result),
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== deep_analysis ======================

async def handle_deep_analysis(params: dict, state: dict) -> dict:
    """深度推理分析（委托给 deep_analysis_node）"""
    from travel_agent.graph.nodes import deep_analysis_node

    async with trace_tool_call("deep_analysis", params, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await deep_analysis_node(state)
        span["output"] = str(result.get("reasoning_chain", ""))[:500]

    observation = f"深度分析完成: {result.get('reasoning_chain', '')[:500]}"
    return {
        **result,
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


# ====================== MCP 通用直通 ======================

async def _handle_mcp_passthrough(server: str, tool: str, state_key: str,
                                   params: dict, state: dict) -> dict:
    """通用 MCP 直通处理"""
    from travel_agent.tools.mcp_tools import get_mcp_manager
    manager = await get_mcp_manager()

    async with trace_tool_call(tool, params, session_id=str(state.get("session_id", "")), user_id=state.get("user_id")) as span:
        result = await manager.call_tool(server, tool, **params)
        span["output"] = str(result)[:500]

    observation = f"{tool} 结果: {str(result)[:500]}"
    return {
        state_key: str(result),
        "current_observation": observation,
        "action_history": [state.get("current_action", {})],
    }


async def handle_gaode_poi_search(params: dict, state: dict) -> dict:
    return await _handle_mcp_passthrough("Gaode Server", "maps_text_search", "rag_results", params, state)


async def handle_gaode_geo(params: dict, state: dict) -> dict:
    return await _handle_mcp_passthrough("Gaode Server", "maps_geo", "driving_info", params, state)


async def handle_gaode_driving(params: dict, state: dict) -> dict:
    return await _handle_mcp_passthrough("Gaode Server", "maps_direction_driving", "driving_info", params, state)


# ====================== Handler 注册表 ======================

HANDLER_MAP: Dict[str, Any] = {}


def register_all_handlers():
    """将所有 handler 注册到 HANDLER_MAP"""
    global HANDLER_MAP
    HANDLER_MAP = {
        "final_answer": handle_final_answer,
        "rag_search": handle_rag_search,
        "train_query": handle_train_query,
        "gaode_weather": handle_gaode_weather,
        "gaode_hotel_search": handle_gaode_hotel_search,
        "lucky_day": handle_lucky_day,
        "flight_query": handle_flight_query,
        "deep_analysis": handle_deep_analysis,
        "gaode_poi_search": handle_gaode_poi_search,
        "gaode_geo": handle_gaode_geo,
        "gaode_driving": handle_gaode_driving,
    }
    return HANDLER_MAP


def get_handler(tool_name: str):
    """获取工具的处理函数，未注册则返回 None"""
    if not HANDLER_MAP:
        register_all_handlers()
    return HANDLER_MAP.get(tool_name)
