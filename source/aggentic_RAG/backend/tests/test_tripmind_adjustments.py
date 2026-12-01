from datetime import date
from decimal import Decimal
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from .test_tripmind_contracts import valid_plan
from travel_agent.tripmind.adjustments import adjust
from travel_agent.tripmind.models import AdjustRequest
from travel_agent.tripmind.editing import EditIntent, parse_edit
from travel_agent.tripmind.storage import Store


@pytest.mark.asyncio
async def test_reduce_cost_only_when_user_explicitly_removes_lodging():
    original = valid_plan(); before = original.model_dump_json()
    changed = await adjust(original, AdjustRequest(expected_version=1, budget="500", needs_lodging=False))
    assert changed.validation.passed and changed.costs.estimated_max == Decimal("500")
    assert changed.days == original.days
    assert original.model_dump_json() == before
    assert changed.request.budget == 500 and not changed.request.needs_lodging
    with pytest.raises(ValueError, match="超过调整后的预算"):
        await adjust(original, AdjustRequest(expected_version=1, budget="500"))
    assert original.model_dump_json() == before


@pytest.mark.asyncio
async def test_date_shift_refreshes_weather_and_preserves_every_activity():
    class Weather:
        async def weather(self, request):
            assert request.start_date == date(2030, 6, 1) and request.end_date == date(2030, 6, 2)
            return {}, [], ["该日期无有效预报"]
    original = valid_plan()
    changed = await adjust(original, AdjustRequest(expected_version=1, start_date="2030-06-01"), Weather())
    assert [day.date for day in changed.days] == [date(2030, 6, 1), date(2030, 6, 2)]
    assert changed.validation.passed
    for old, new in zip(original.days, changed.days):
        assert old.activities == new.activities and old.transfers == new.transfers
        assert new.weather["status"] == "unavailable"
    assert original.days[0].date == date(2030, 5, 1)


@pytest.mark.asyncio
async def test_natural_adjustment_requires_explicit_fields_and_no_mixed_scope():
    async def ask(role, schema, payload):
        assert "request" in payload
        return EditIntent(action="adjust_constraints", budget="500", needs_lodging=False)
    command = await parse_edit(valid_plan(), "取消住宿，预算降至500元", SimpleNamespace(ask=ask))
    assert isinstance(command, AdjustRequest) and command.budget == 500 and command.needs_lodging is False
    async def ambiguous(*args):
        return EditIntent(action="adjust_constraints", clarification="请明确新的预算金额")
    with pytest.raises(ValueError, match="明确"):
        await parse_edit(valid_plan(), "省钱一些", SimpleNamespace(ask=ambiguous))
    async def mixed(*args):
        return EditIntent(action="adjust_constraints", start_date="2030-06-01", day_index=0, keyword="博物馆")
    with pytest.raises(ValueError, match="分开"):
        await parse_edit(valid_plan(), "同时改日期和景点", SimpleNamespace(ask=mixed))


@pytest.mark.parametrize("body", [{}, {"budget": "-1"}, {"budget": "1.001"}, {"budget": "1000001"}])
def test_invalid_adjustments_are_rejected(body):
    with pytest.raises(ValidationError):
        AdjustRequest(expected_version=1, **body)


@pytest.mark.asyncio
async def test_adjust_api_versions_conflicts_isolation_and_rollback(client, register_user):
    uid, token = register_user("adjust_owner")
    _, other = register_user("adjust_other")
    store = Store(); first = store.create(uid, valid_plan())
    path = f"/api/tripmind/plans/{first.plan_id}/adjust"
    headers = {"Authorization": "Bearer " + token}
    async with await client() as c:
        body = {"expected_version": 1, "budget": "500", "needs_lodging": False}
        assert (await c.post(path, json=body)).status_code == 401
        assert (await c.post(path, json=body, headers={"Authorization": "Bearer " + other})).status_code == 404
        rejected = await c.post(path, json={"expected_version": 1, "budget": "100"}, headers=headers)
        assert rejected.status_code == 422 and store.get(uid, first.plan_id).version == 1
        changed = await c.post(path, json=body, headers=headers)
        assert changed.status_code == 200 and changed.json()["version"] == 2
        assert changed.json()["days"] == first.model_dump(mode="json")["days"]
        assert (await c.post(path, json=body, headers=headers)).status_code == 409
        restored = store.restore(uid, first.plan_id, 2, 1)
        assert restored.version == 3 and restored.request.needs_lodging
