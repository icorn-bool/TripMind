"""Grounded provider boundary, reusing the upstream map adapter and RAG store."""
from __future__ import annotations
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
from urllib.parse import quote
from .models import Evidence, Poi, Transfer, TravelRequest, ToolResult
from ..tools.amap_adapter import AmapRestAdapter

ANCILLARY = ("停车场", "出入口", "入口", "出口", "售票", "公交", "地铁", "厕所", "卫生间", "酒店", "宾馆", "餐厅", "饭店", "商店", "服务中心", "游客中心")
INDOOR = ("博物馆", "美术馆", "科技馆", "纪念馆", "展览馆", "艺术馆")


def useful_poi(raw: dict) -> bool:
    name = raw.get("name", "")
    return (isinstance(name, str) and not any(word in name for word in ANCILLARY)
            and (str(raw.get("typecode", "")).startswith("11") or any(word in name for word in INDOOR)))


def evidence_id(kind, key):
    return f"{kind}:" + hashlib.sha256(key.encode()).hexdigest()[:24]


class Providers:
    def __init__(self, adapter=None):
        self.adapter = adapter or AmapRestAdapter(os.getenv("AMAP_WEB_SERVICE_KEY", ""))
        self.calls = 0
        self._cache = {}
        self._limit = asyncio.Semaphore(4)

    async def call(self, name, **params) -> ToolResult:
        key = (name, json.dumps(params, sort_keys=True, ensure_ascii=False))
        if key in self._cache:
            return self._cache[key].model_copy(deep=True)
        if self.calls >= 32:
            return ToolResult(status="error", provider="amap", error="工具调用次数已达上限")
        self.calls += 1
        try:
            async with self._limit:
                raw = await self.adapter.call_tool(name, params)
            result = ToolResult(status="ok", provider="amap", data=raw,
                                retrieved_at=raw["retrieved_at"], source_url=raw["source_url"])
        except Exception:
            result = ToolResult(status="unavailable", provider="amap", error="地图服务暂不可用，请检查配额、服务权限或稍后重试")
        self._cache[key] = result
        return result.model_copy(deep=True)

    async def search(self, city: str, keyword: str, indoor_only=False):
        result = await self.call("maps_text_search", city=city, keywords=keyword)
        if result.status != "ok":
            raise ValueError(result.error)
        pois, refs = [], []
        for raw in result.data.get("pois") or []:
            if not useful_poi(raw) or not raw.get("id"):
                continue
            provider_city = raw.get("cityname")
            if not isinstance(provider_city, str) or city.removesuffix("市") not in provider_city + str(raw.get("adname", "")):
                continue
            indoor = any(word in raw["name"] for word in INDOOR)
            if indoor_only and not indoor:
                continue
            try:
                lng, lat = map(float, raw["location"].split(","))
                source = evidence_id("poi", raw["id"])
                poi = Poi(poi_id=raw["id"], name=raw["name"], longitude=lng, latitude=lat,
                          address=raw.get("address") if isinstance(raw.get("address"), str) else "",
                          indoor=indoor, source_id=source)
            except (ValueError, KeyError, TypeError):
                continue
            pois.append(poi)
            refs.append(Evidence(source_id=source, source_type="poi", provider="amap", source_url=result.source_url,
                                 retrieved_at=result.retrieved_at, fields={**poi.model_dump(), "city": provider_city + str(raw.get("adname", ""))}))
        return pois, refs

    async def attractions(self, request: TravelRequest):
        keywords = ["博物馆", "美术馆", "科技馆", "纪念馆"] if request.indoor_only else ["景点", "公园", "博物馆", "历史景点"]
        if request.preferences and not request.indoor_only:
            keywords[-1] = request.preferences[0]
        results = await asyncio.gather(*(self.search(request.destination, key, request.indoor_only) for key in keywords), return_exceptions=True)
        pois, refs = {}, {}
        for result in results:
            if isinstance(result, Exception):
                continue
            for poi in result[0]: pois[poi.poi_id] = poi
            for ref in result[1]: refs[ref.source_id] = ref
        needed = request.day_count * request.activities_per_day
        if len(pois) < needed:
            raise ValueError(f"仅获得{len(pois)}个可核验景点，少于所需{needed}个；请减少每日景点数或调整偏好")
        return list(pois.values()), list(refs.values())

    async def weather(self, request):
        result = await self.call("maps_weather", city=request.destination)
        if result.status != "ok":
            return {}, [], ["天气查询失败；未生成天气预报，请在出行前核实"]
        forecasts = {day["date"]: day for day in result.data.get("forecasts", []) if day.get("date")}
        source = evidence_id("weather", request.destination + result.retrieved_at.isoformat())
        ref = Evidence(source_id=source, source_type="weather", provider="amap", source_url=result.source_url,
                       retrieved_at=result.retrieved_at, fields={"city": request.destination, "forecasts": forecasts})
        return forecasts, [ref], []

    async def knowledge(self, city, query=None, knowledge_type="travel_guide", max_age_days=None):
        from ..tools.rag_tool import get_rag_instance
        rag = await asyncio.to_thread(get_rag_instance)
        if not rag.vector_store:
            return []
        if not city or not city.strip():
            return []  # Ambiguous destination cannot select a city-specific source.
        filters = [{"city": city.removesuffix("市")}, {"knowledge_type": knowledge_type}]
        if max_age_days is not None:
            if max_age_days < 0:
                raise ValueError("资料新鲜度天数不能为负数")
            # Unknown publication dates are excluded rather than using index time as publication time.
            filters.append({"publication_epoch": {"$gte": datetime.now(timezone.utc).timestamp() - max_age_days*86400}})
        scored = await asyncio.to_thread(rag.vector_store.similarity_search_with_score,
                                         query or f"{city} 旅游攻略 景点", k=5, filter={"$and": filters})
        # Calibrated on separate small queries, before held-out evaluation; not a fact guarantee.
        # Existing collections use Chroma's default L2 distance. This is the same
        # normalization as LangChain, clamped so irrelevant results do not log document text.
        docs = [doc for doc, distance in scored if max(0.0, min(1.0, 1.0-distance/math.sqrt(2))) >= 0.4][:3]
        refs = []
        for doc in docs:
            key = doc.metadata.get("chunk_id") or hashlib.sha256(doc.page_content.encode()).hexdigest()
            source = evidence_id("guide", str(key))
            filename = Path(doc.metadata.get("source", "unknown")).name
            refs.append(Evidence(source_id=source, source_type="local_guide", provider="local_rag",
                                 source_url=doc.metadata.get("source_url", ""),
                                 retrieved_at=datetime.now(timezone.utc), fields={"city": city, "title": doc.metadata.get("title", filename), "text": doc.page_content[:700], "freshness": "未核实发布日期，价格和开放时间待确认", "document_id": doc.metadata.get("document_id", ""),
                                      "chunk_id": str(key), "published_at": doc.metadata.get("published_at", "unknown"),
                                      "collected_at": doc.metadata.get("collected_at", "unknown"), "knowledge_type": knowledge_type}))
        return refs

    async def route(self, a: Poi, b: Poi, request):
        names = {"walking": "maps_direction_walking", "driving": "maps_direction_driving", "transit": "maps_direction_transit_integrated"}
        result = await self.call(names[request.transport], origin=f"{a.longitude},{a.latitude}", destination=f"{b.longitude},{b.latitude}", city=request.destination)
        if result.status != "ok":
            raise ValueError("路线查询不可用，无法验证景点间的交通时间")
        paths = result.data.get("route", {}).get("transits" if request.transport == "transit" else "paths") or []
        if not paths:
            raise ValueError("未返回可用路线，不能估造交通时间")
        path = paths[0]
        try:
            minutes = math.ceil(float(path["duration"]) / 60)
            distance = math.ceil(float(path["distance"]))
        except (KeyError, TypeError, ValueError):
            raise ValueError("路线缺少有效的距离和时长") from None
        source = evidence_id("route", f"{request.transport}:{a.poi_id}:{b.poi_id}")
        transfer = Transfer(from_poi_id=a.poi_id, to_poi_id=b.poi_id, mode=request.transport,
                            duration_minutes=minutes, distance_meters=distance, source_id=source)
        ref = Evidence(source_id=source, source_type="route", provider="amap", source_url=result.source_url,
                       retrieved_at=result.retrieved_at, fields=transfer.model_dump())
        return transfer, ref
