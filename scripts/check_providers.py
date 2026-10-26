"""Check credential presence; --live makes small real provider requests."""
import argparse
import asyncio
import json
from datetime import datetime, timezone
from workspace_config import load

root, _ = load()
from travel_agent.config import settings
import os

parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true")
args = parser.parse_args()
report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "live": args.live,
          "provider": settings.LLM_PROVIDER, "base_url": settings.LLM_BASE_URL,
          "model": settings.LLM_DEFAULT_MODEL,
          "chat_key_configured": bool(settings.LLM_API_KEY),
          "amap_key_configured": bool(os.getenv("AMAP_WEB_SERVICE_KEY")),
          "embedding_provider": settings.EMBEDDING_PROVIDER, "checks": []}

async def probe():
    if settings.LLM_API_KEY:
        from app.services.model_config_service import get_llm_for_module
        try:
            reply = await get_llm_for_module("planner").ainvoke("只回复 OK", max_tokens=16)
            report["checks"].append({"service": "chat", "passed": bool(reply.content)})
        except Exception as exc:
            # Do not print request headers, URLs, or upstream bodies.
            report["checks"].append({"service": "chat", "passed": False, "error_type": type(exc).__name__,
                                     "http_status": getattr(exc, "status_code", None)})
    else:
        report["checks"].append({"service": "chat", "passed": False, "state": "missing_key"})
    if os.getenv("AMAP_WEB_SERVICE_KEY"):
        from travel_agent.tools.amap_adapter import AmapRestAdapter
        adapter = AmapRestAdapter(os.environ["AMAP_WEB_SERVICE_KEY"])
        locations = []
        for name, params in [("maps_text_search", {"keywords": "断桥残雪", "city": "杭州"}), ("maps_text_search", {"keywords": "平湖秋月", "city": "杭州"}), ("maps_weather", {"city": "杭州"})]:
            try:
                result = await adapter.call_tool(name, params)
                detail = {"service": name, "passed": True, "provider": result["provider"]}
                if name == "maps_text_search":
                    pois = result.get("pois") or []
                    assert pois and pois[0].get("id") and pois[0].get("location")
                    locations.append(pois[0]["location"])
                    detail.update(poi_id=pois[0]["id"], name=pois[0]["name"])
                else:
                    assert result.get("forecasts")
                    detail["forecast_dates"] = [day["date"] for day in result["forecasts"]]
                report["checks"].append(detail)
            except Exception as exc:
                report["checks"].append({"service": name, "passed": False, "error_type": type(exc).__name__})
        if len(locations) == 2:
            try:
                result = await adapter.call_tool("maps_direction_walking", {"origin": locations[0], "destination": locations[1]})
                paths = result.get("route", {}).get("paths") or []
                assert paths and int(paths[0]["duration"]) >= 0
                report["checks"].append({"service": "maps_direction_walking", "passed": True, "distance_m": paths[0]["distance"], "duration_seconds": paths[0]["duration"]})
            except Exception as exc:
                report["checks"].append({"service": "maps_direction_walking", "passed": False, "error_type": type(exc).__name__})
    else:
        report["checks"].append({"service": "amap", "passed": False, "state": "missing_key"})

if args.live:
    asyncio.run(probe())
output = root / ("docs/provider-readiness.json" if args.live else "docs/provider-config.json")
output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
raise SystemExit(0 if not args.live or all(item["passed"] for item in report["checks"]) else 2)
