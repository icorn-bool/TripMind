import asyncio
from datetime import datetime, timezone
import pytest
from travel_agent.tripmind.models import TravelRequest, Poi, Evidence, Transfer
from travel_agent.tripmind.workflow import generate, Selection, Advice, ScheduleDraft


class FakeProviders:
    def __init__(self, weather_missing=False, barrier=False):
        self.calls = 0
        self.weather_missing = weather_missing
        self.barrier = barrier
        self.attr_started, self.weather_started = asyncio.Event(), asyncio.Event()

    async def attractions(self, request):
        self.attr_started.set()
        if self.barrier: await self.weather_started.wait()
        pois = [Poi(poi_id=f"P{i}", name=f"测试博物馆{i}", longitude=120+i/1000, latitude=30,
                    indoor=True, source_id=f"poi-{i}") for i in range(request.day_count*request.activities_per_day)]
        return pois, [Evidence(source_id=p.source_id, source_type="poi", provider="fake", source_url="https://example.test/poi", retrieved_at=datetime.now(timezone.utc), fields=p.model_dump()) for p in pois]

    async def weather(self, request):
        self.weather_started.set()
        if self.barrier: await self.attr_started.wait()
        return {}, [], ["离线测试：预报不可用"]

    async def knowledge(self, city): return []

    async def route(self, a, b, request):
        self.calls += 1
        transfer = Transfer(from_poi_id=a.poi_id, to_poi_id=b.poi_id, mode=request.transport, duration_minutes=10,
                            distance_meters=700, source_id=f"route-{a.poi_id}-{b.poi_id}")
        return transfer, Evidence(source_id=transfer.source_id, source_type="route", provider="fake",
                                  source_url="https://example.test/route", retrieved_at=datetime.now(timezone.utc), fields=transfer.model_dump())


class FakeLLM:
    def __init__(self, bad_attempts=0, unknown_poi=False):
        self.calls = 0
        self.planners = 0
        self.bad_attempts = bad_attempts
        self.unknown_poi = unknown_poi
        self.roles = []

    async def ask(self, role, schema, payload):
        self.calls += 1; self.roles.append(role)
        if schema is Selection:
            ids = [p["poi_id"] for p in payload["verified_pois"]]
            if self.unknown_poi: ids[0] = "invented-poi"
            return Selection(poi_ids=ids, rationale="离线测试候选排序")
        if schema is Advice:
            return Advice(recommendations=["离线测试建议；费用未核实"])
        self.planners += 1
        draft = ScheduleDraft.model_validate(payload["suggested_schedule"])
        if self.planners <= self.bad_attempts:
            draft.days[0].activities.reverse()
        return draft


def req(**changes):
    return TravelRequest.model_validate({"destination": "杭州", "start_date": "2030-05-01", "end_date": "2030-05-02", "budget": "2000", **changes})


@pytest.mark.asyncio
async def test_parallel_experts_and_grounded_output():
    providers, llm = FakeProviders(barrier=True), FakeLLM()
    plan = await asyncio.wait_for(generate(req(), providers, llm), timeout=3)
    assert plan.validation.passed
    assert set(llm.roles) == {"attraction", "weather", "budget", "planner"}
    assert all(day.weather["status"] == "unavailable" for day in plan.days)
    assert [x["node"] for x in plan.trace[:-1]].index("collector") > 1
    assert "invented" not in plan.model_dump_json()


@pytest.mark.asyncio
async def test_changed_route_order_is_repaired_without_new_tool_queries():
    providers, llm = FakeProviders(), FakeLLM(bad_attempts=1)
    plan = await generate(req(), providers, llm)
    assert plan.validation.passed
    assert llm.planners == 2
    assert providers.calls == 2


@pytest.mark.asyncio
async def test_repair_loop_is_bounded_and_bad_plan_is_rejected():
    llm = FakeLLM(bad_attempts=100)
    with pytest.raises(ValueError, match="校验未通过"):
        await generate(req(), FakeProviders(), llm)
    assert llm.planners == 3


@pytest.mark.asyncio
async def test_hallucinated_poi_is_rejected():
    with pytest.raises(ValueError, match="拒绝生成虚假地点"):
        await generate(req(), FakeProviders(), FakeLLM(unknown_poi=True))


@pytest.mark.asyncio
async def test_insufficient_budget_stops_before_model_calls():
    llm = FakeLLM()
    with pytest.raises(ValueError, match="超过预算"):
        await generate(req(budget="100"), FakeProviders(), llm)
    assert llm.calls == 0


class BudgetFormatFailure(FakeLLM):
    async def ask(self, role, schema, payload):
        from travel_agent.tripmind.workflow import StructuredOutputError
        if role == "budget":
            self.calls += 2
            raise StructuredOutputError("预算格式自动修复失败")
        return await super().ask(role, schema, payload)


@pytest.mark.asyncio
async def test_optional_budget_prose_failure_keeps_exact_estimates_and_valid_plan():
    from travel_agent.tripmind.validation import estimate_budget
    request = req()
    plan = await generate(request, FakeProviders(), BudgetFormatFailure())
    expected = estimate_budget(request, 4)
    assert plan.validation.passed
    assert plan.costs.items == expected.items
    assert plan.costs.estimated_max == expected.estimated_max == 680
    assert plan.costs.estimated_min == expected.estimated_min
    assert "未生成专家建议" in plan.costs.recommendations[0]
    budget_trace = next(item for item in plan.trace if item.get("node") == "budget")
    assert budget_trace["advice_status"] == "rule_based"


@pytest.mark.asyncio
async def test_budget_fallback_never_bypasses_budget_limit():
    llm = BudgetFormatFailure()
    with pytest.raises(ValueError, match="超过预算"):
        await generate(req(budget="100"), FakeProviders(), llm)
    assert llm.calls == 0


@pytest.mark.asyncio
async def test_non_budget_structured_failure_still_rejects_plan():
    from travel_agent.tripmind.workflow import StructuredOutputError
    class WeatherFormatFailure(FakeLLM):
        async def ask(self, role, schema, payload):
            if role == "weather":
                raise StructuredOutputError("天气格式自动修复失败")
            return await super().ask(role, schema, payload)
    with pytest.raises(StructuredOutputError, match="天气"):
        await generate(req(), FakeProviders(), WeatherFormatFailure())
