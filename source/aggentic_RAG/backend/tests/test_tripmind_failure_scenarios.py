from datetime import datetime, timezone
import pytest
from .test_tripmind_workflow import FakeProviders, FakeLLM, req
from travel_agent.tripmind.models import Evidence
from travel_agent.tripmind.workflow import Advice, generate


@pytest.mark.asyncio
async def test_rain_evidence_is_dated_and_not_extrapolated_to_missing_days():
    class Rain(FakeProviders):
        async def weather(self, request):
            forecasts = {str(request.start_date): {"date": str(request.start_date), "dayweather": "小雨"}}
            ref = Evidence(source_id="rain", source_type="weather", provider="explicit_test_fixture",
                           source_url="https://example.test/weather", retrieved_at=datetime.now(timezone.utc),
                           fields={"forecasts": forecasts})
            return forecasts, [ref], []
    class RainLLM(FakeLLM):
        async def ask(self, role, schema, payload):
            if role == "weather":
                self.calls += 1
                assert payload["actual_forecasts"]["2030-05-01"]["dayweather"] == "小雨"
                return Advice(recommendations=["有小雨预报的日期优先室内活动，其他日期天气未知"])
            return await super().ask(role, schema, payload)
    plan = await generate(req(indoor_only=True), Rain(), RainLLM())
    assert plan.validation.passed
    assert plan.days[0].weather["data"]["dayweather"] == "小雨"
    assert plan.days[1].weather["status"] == "unavailable"
    assert all(activity.indoor for day in plan.days for activity in day.activities)


@pytest.mark.asyncio
async def test_missing_mandatory_route_never_produces_a_valid_plan():
    class NoRoute(FakeProviders):
        async def route(self, *args): raise ValueError("路线证据不可用")
    with pytest.raises(ValueError, match="路线证据不可用"):
        await generate(req(), NoRoute(), FakeLLM())


@pytest.mark.asyncio
async def test_job_failure_is_replayable_and_does_not_save_a_plan(client, register_user, monkeypatch):
    from app.routers import tripmind
    monkeypatch.setattr(tripmind, "jobs", tripmind.Jobs())
    async def failure(request, emit):
        raise ValueError("路线证据不可用")
    monkeypatch.setattr(tripmind, "generate", failure)
    _, token = register_user("failed_job_owner")
    headers = {"Authorization": "Bearer " + token}
    async with await client() as c:
        response = await c.post("/api/tripmind/jobs", headers=headers, json=req().model_dump(mode="json"))
        assert response.status_code == 202
        path = f"/api/tripmind/jobs/{response.json()['job_id']}/events"
        first = await c.get(path, headers=headers)
        assert '"type": "error"' in first.text and "路线证据不可用" in first.text
        assert '"type": "error"' in (await c.get(path, headers=headers)).text
        assert (await c.get("/api/tripmind/plans", headers=headers)).json() == []
