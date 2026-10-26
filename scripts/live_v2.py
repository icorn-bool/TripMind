"""Real standalone V2 graph probe; all resulting facts retain provider references."""
import asyncio
from datetime import datetime, timedelta, timezone
import json
from workspace_config import load
root, _ = load()
from travel_agent.tripmind.models import TravelRequest
from travel_agent.tripmind.workflow import generate

today = datetime.now(timezone(timedelta(hours=8))).date()
request = TravelRequest(destination="杭州", start_date=today+timedelta(days=1), end_date=today+timedelta(days=2),
                        budget="2000", preferences=["历史文化"], activities_per_day=2)
async def progress(event):
    print(event.get("node"), event.get("status"), flush=True)
plan = asyncio.run(generate(request, emit=progress))
(root / "docs/v2-live-plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
summary = {"passed": plan.validation.passed, "days": len(plan.days), "activities": sum(len(d.activities) for d in plan.days),
           "estimated_max": str(plan.costs.estimated_max), "budget": str(plan.request.budget),
           "reference_types": sorted({ref.source_type for ref in plan.references}), "trace": plan.trace,
           "note": "Costs and opening hours remain unverified; place IDs, coordinates, routes and in-range forecasts are from Amap"}
(root / "docs/stage3-live-results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))
