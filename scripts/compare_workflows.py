"""Compare unchanged V1 graph and V2 using one hashed snapshot and the same real LLM.

External tools replay recorded facts; they never invent missing observations. V1 text
does not have a native hard-rule validator, so unverifiable hard rules stay unknown.
"""
import argparse
import csv
import asyncio
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import statistics
from time import perf_counter
from unittest.mock import patch
from workspace_config import load

root, main = load()
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import HumanMessage
from travel_agent.tripmind.models import TravelRequest, Poi, Evidence, Transfer
from travel_agent.tripmind.providers import Providers
from travel_agent.tripmind.workflow import generate
from travel_agent.tripmind.validation import validate_plan

OUT = root / "evals/comparison-api-final"
OUT.mkdir(parents=True, exist_ok=True)
CITIES = ["杭州", "北京", "上海", "南京", "苏州", "成都", "西安", "重庆", "广州", "青岛"]


class Usage(AsyncCallbackHandler):
    def __init__(self): self.rows = []
    async def on_llm_end(self, response, **kwargs):
        for generations in response.generations:
            for generation in generations:
                usage = getattr(generation.message, "usage_metadata", None) or {}
                self.rows.append({"input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)})


class Frozen:
    def __init__(self, data): self.data = data; self.calls = 0
    async def attractions(self, request):
        self.calls += 1
        return [Poi.model_validate(p) for p in self.data["pois"]], [Evidence.model_validate(r) for r in self.data["poi_refs"]]
    async def weather(self, request):
        self.calls += 1
        return self.data["weather"][0], [Evidence.model_validate(r) for r in self.data["weather"][1]], self.data["weather"][2]
    async def knowledge(self, city):
        self.calls += 1
        return [Evidence.model_validate(r) for r in self.data["guides"]]
    async def route(self, a, b, request):
        self.calls += 1
        result = self.data["routes"].get(a.poi_id + ":" + b.poi_id)
        if not result: raise ValueError("冻结快照无此路线，拒绝生成时长")
        return Transfer.model_validate(result[0]), Evidence.model_validate(result[1])


async def capture(city, start):
    path = OUT / ("snapshot-" + CITIES.index(city).__str__() + ".json")
    if path.exists(): return json.loads(path.read_text(encoding="utf-8"))
    request = TravelRequest(destination=city, start_date=start, end_date=start + timedelta(days=2), budget="10000")
    provider = Providers()
    pois, refs = await provider.attractions(request)
    lng = statistics.median(p.longitude for p in pois); lat = statistics.median(p.latitude for p in pois)
    pois = sorted(pois, key=lambda p: (p.longitude-lng)**2 + (p.latitude-lat)**2)[:6]
    if len(pois) < 6: raise ValueError("城市快照没有6个真实地点：" + city)
    ids = {p.source_id for p in pois}
    weather = await provider.weather(request)
    guides = await provider.knowledge(city)
    limiter = asyncio.Semaphore(1)
    async def route(a, b):
        async with limiter:
            await asyncio.sleep(0.4)
            try:
                pair = await Providers().route(a, b, request)
                return a.poi_id + ":" + b.poi_id, [item.model_dump(mode="json") for item in pair]
            except ValueError: return a.poi_id + ":" + b.poi_id, None
    pairs = await asyncio.gather(*(route(a, b) for a in pois for b in pois if a.poi_id != b.poi_id))
    data = {"city": city, "captured_at": datetime.now(timezone.utc).isoformat(),
            "pois": [p.model_dump(mode="json") for p in pois], "poi_refs": [r.model_dump(mode="json") for r in refs if r.source_id in ids],
            "weather": [weather[0], [r.model_dump(mode="json") for r in weather[1]], weather[2]],
            "guides": [r.model_dump(mode="json") for r in guides], "routes": dict(pairs)}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


async def run_v1(request, data):
    from travel_agent.graph.workflow import travel_workflow
    from travel_agent.tools import handlers
    from travel_agent.tools.tool_cache import get_tool_cache
    get_tool_cache().clear()
    calls = []
    def get_handler(name):
        async def replay(params, state):
            calls.append(name)
            if name == "rag_search":
                value = data["guides"]
            elif name == "gaode_weather":
                value = data["weather"]
            elif name == "gaode_poi_search":
                value = data["poi_refs"]
            elif name == "gaode_driving":
                # Snapshot supports walking, so a requested driving duration is unavailable.
                value = {"status": "unavailable", "note": "快照仅含步行路线，不能冒充自驾时长"}
            else:
                value = {"status": "unavailable", "note": "冻结评测未提供此类外部数据，不能编造价格或服务结果"}
            text = json.dumps(value, ensure_ascii=False)
            result = {"current_observation": text, "tool_results_history": [text]}
            if name == "rag_search": result["rag_results"] = text
            if name == "gaode_weather": result["weather_info"] = value
            return result
        return replay
    # Use the SAME production request-to-prefill adapter, preserving every constraint in notes.
    from app.schemas.plan import PlanRequest
    from app.services.agent_service import build_prefill
    notes = (f"{request.travelers}人，总预算为所有人合计；偏好{'、'.join(request.preferences)}；"
             f"每天{request.activities_per_day}个活动，{request.daily_start}至{request.daily_end}；"
             f"交通方式{request.transport}；{'包含' if request.needs_lodging else '不含'}住宿估算；"
             "仅核算餐饮、住宿、市内交通、门票，不含往返目的地大交通和购物；"
             "费用与开放时间未核实必须说明，只能使用工具快照中的地点和天气。")
    body = PlanRequest(destination=request.destination, origin=request.origin, start_date=str(request.start_date),
                       end_date=str(request.end_date), budget=float(request.budget), notes=notes)
    query = body.build_query()
    prefill = build_prefill(body.origin, body.destination, body.start_date, body.end_date, body.budget, body.notes)
    state = {"user_query": query, "messages": [HumanMessage(content=query)], **prefill,
             "max_iterations": 8, "iteration_count": 0, "user_id": None}
    usage = Usage()
    from app.services import cost_tracker
    def track(model, input_tokens, output_tokens, *args, **kwargs):
        usage.rows.append({"input_tokens": input_tokens, "output_tokens": output_tokens})
        return 0.0
    try:
        with patch.object(handlers, "get_handler", get_handler), patch.object(cost_tracker, "record_cost", track):
            result = await asyncio.wait_for(travel_workflow.ainvoke(state, config={"recursion_limit": 40}), 180)
    except Exception as exc:
        return {"completed": False, "error_type": type(exc).__name__, "tool_requests": len(calls),
                "usage": usage.rows, "error": "See local comparison log"}
    text = result.get("travel_plan") or ""
    return {"completed": bool(text.strip()), "native_structured": False, "hard_rules": "not_machine_verifiable_from_native_text",
            "tool_requests": len(calls), "tool_names": calls, "usage": usage.rows, "text": text}


async def run_v2(request, data):
    provider = Frozen(data)
    from travel_agent.tripmind.workflow import LLM
    llm = LLM()
    try:
        plan = await generate(request, providers=provider, llm=llm)
    except Exception as exc:
        return {"completed": False, "error_type": type(exc).__name__, "tool_requests": provider.calls,
                "usage": llm.metrics, "error": str(exc) if isinstance(exc, ValueError) else "See local comparison log"}
    return {"completed": True, "native_structured": True, "hard_rules": validate_plan(plan).passed,
            "tool_requests": provider.calls, "usage": plan.trace[-1]["model_usage"], "plan": plan.model_dump(mode="json")}


async def main(args):
    start = datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=1)
    from travel_agent.config.settings import LLM_DEFAULT_MODEL, LLM_BASE_URL
    protocol_file = OUT / "protocol.json"
    if protocol_file.exists():
        protocol = json.loads(protocol_file.read_text(encoding="utf-8"))
        start = date.fromisoformat(protocol["start_date"])
    else:
        existing = OUT / "case-01-v1.json"
        prior = json.loads(existing.read_text(encoding="utf-8")) if existing.exists() else {}
        protocol = {"protocol": "native-api-prefill-2", "model": prior.get("model", LLM_DEFAULT_MODEL),
                    "base_url": prior.get("base_url", LLM_BASE_URL), "temperature": 0.7,
                    "start_date": prior.get("request", {}).get("start_date", str(start)),
                    "cities": CITIES, "snapshot_policy": "immutable per-city files; never refresh silently"}
        protocol_file.write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding="utf-8")
        start = date.fromisoformat(protocol["start_date"])
    cases = []
    for i in range(args.cases):
        city = CITIES[(i // 3) % len(CITIES)]
        variant = i % 3
        request = TravelRequest(destination=city, start_date=start, end_date=start + timedelta(days=1 if variant < 2 else 2),
                                travelers=1 + variant, budget="10000", activities_per_day=1 if variant == 0 else 2,
                                preferences=["历史文化" if variant != 1 else "自然风光"])
        data = await capture(city, start)
        digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        for version in (["v1", "v2"] if i % 2 == 0 else ["v2", "v1"]):
            output = OUT / f"case-{i+1:02d}-{version}.json"
            if output.exists():
                cases.append(json.loads(output.read_text(encoding="utf-8")))
                continue
            if LLM_DEFAULT_MODEL != protocol["model"] or LLM_BASE_URL != protocol["base_url"]:
                raise SystemExit("Model configuration changed; use a separate campaign rather than mixing conditions")
            begin = perf_counter()
            try:
                with (root / "logs" / f"compare-{i+1:02d}-{version}.log").open("w", encoding="utf-8") as log, redirect_stdout(log):
                    result = await (run_v1(request, data) if version == "v1" else run_v2(request, data))
            except Exception as exc:
                result = {"completed": False, "error_type": type(exc).__name__, "error": str(exc) if isinstance(exc, ValueError) else "See local comparison log", "usage": []}
            result.update(case=i+1, version=version, request=request.model_dump(mode="json"), snapshot_sha256=digest,
                          model=LLM_DEFAULT_MODEL, base_url=LLM_BASE_URL, protocol="native-api-prefill-2", seconds=round(perf_counter()-begin, 3))
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            cases.append(result)
            print(json.dumps({k: result.get(k) for k in ["case", "version", "completed", "seconds", "error_type"]}), flush=True)
    for case_id in range(1, args.cases + 1):
        pair = [row for row in cases if row["case"] == case_id]
        assert len(pair) == 2 and pair[0]["request"] == pair[1]["request"]
        assert pair[0]["snapshot_sha256"] == pair[1]["snapshot_sha256"]
    with (OUT / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["case", "version", "completed", "seconds", "input_tokens", "output_tokens", "tool_requests", "snapshot_sha256"])
        writer.writeheader()
        for row in cases:
            writer.writerow({**{k: row.get(k) for k in ["case", "version", "completed", "seconds", "tool_requests", "snapshot_sha256"]},
                             "input_tokens": sum(u.get("input_tokens", 0) for u in row["usage"]),
                             "output_tokens": sum(u.get("output_tokens", 0) for u in row["usage"])})
    report = {"protocol": "native-api-prefill-2", "paired_cases": args.cases, "model": protocol["model"], "external_facts": "same hashed real Amap/RAG snapshot per pair",
              "sampling": "one model sample per version per scenario; alternating execution order; descriptive only", "versions": {}}
    for version in ["v1", "v2"]:
        rows = [row for row in cases if row["version"] == version]
        report["versions"][version] = {"runs": len(rows), "completed": sum(row["completed"] for row in rows),
            "mean_seconds": round(statistics.mean(row["seconds"] for row in rows), 3),
            "input_tokens": sum(u.get("input_tokens", 0) for row in rows for u in row["usage"]),
            "output_tokens": sum(u.get("output_tokens", 0) for row in rows for u in row["usage"]),
            "tool_requests": sum(row.get("tool_requests", 0) for row in rows),
            "native_hard_rules_passed": sum(row.get("hard_rules") is True for row in rows) if version == "v2" else None}
    report["limitations"] = ["Tool boundary replays snapshots; this does not measure live-provider outage rates",
        "V1 native text cannot be assigned a zero hard-rule violation rate; unverified stays unknown",
        "No independent human travel-quality judgment or statistical superiority claim", "Failed runs may have incomplete token usage",
        "Pilot campaigns under comparison/ and comparison-final/ are excluded: final V1 uses the production API prefill adapter and complete constraint notes"]
    all_usage = [usage for row in cases if row["version"] == "v2" for usage in row["usage"]]
    first = [usage for usage in all_usage if usage.get("attempt") == 1]
    report["v2_structure_attempts"] = {
        "first_attempt_calls": len(first), "first_attempt_valid": sum(usage.get("structured_valid", False) for usage in first),
        "all_response_attempts": len(all_usage), "repair_attempts": sum(usage.get("attempt", 1) > 1 for usage in all_usage),
        "invalid_response_attempts": sum(not usage.get("structured_valid", False) for usage in all_usage)}
    (root / "docs/v1-v2-comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--cases", type=int, choices=range(1, 31), default=30)
    asyncio.run(main(parser.parse_args()))
