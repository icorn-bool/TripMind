import asyncio
from datetime import datetime, timezone
import pytest
from .test_tripmind_contracts import valid_plan
from .test_tripmind_workflow import FakeProviders
from travel_agent.tripmind.models import ModifyRequest, Poi, Evidence
from travel_agent.tripmind.storage import Store, Conflict
from travel_agent.tripmind.editing import modify


def test_versions_restore_ownership_and_compare_swap(register_user):
    uid, _ = register_user("snapshot_user")
    other, _ = register_user("snapshot_other")
    store = Store()
    first = store.create(uid, valid_plan())
    assert store.list(other) == []
    with pytest.raises(LookupError): store.get(other, first.plan_id)
    changed = first.model_copy(deep=True); changed.change_summary = "测试保存"
    second = store.revise(uid, changed, 1)
    assert second.version == 2
    with pytest.raises(Conflict): store.revise(uid, changed, 1)
    restored = store.restore(uid, first.plan_id, 2, 1)
    assert restored.version == 3
    assert restored.days == first.days
    assert [v["version"] for v in store.versions(uid, first.plan_id)] == [3,2,1]
    assert store.get(uid, first.plan_id, 1).model_dump() == first.model_dump()
    with pytest.raises(LookupError): store.delete(other, first.plan_id)
    store.delete(uid, first.plan_id)
    with pytest.raises(LookupError): store.get(uid, first.plan_id)


def test_invalid_plan_cannot_be_saved_by_forging_passed_flag(register_user):
    uid,_ = register_user("invalid_save")
    plan = valid_plan(); plan.validation.passed = True
    plan.days[0].activities[0].name = "虚构景点"
    with pytest.raises(ValueError, match="不能保存"): Store().create(uid, plan)


class EditProviders(FakeProviders):
    async def search(self, city, keyword, indoor_only=False):
        poi = Poi(poi_id="NEW", name="真实替代博物馆", longitude=120.11, latitude=30.1, indoor=True, source_id="new-poi")
        ref = Evidence(source_id=poi.source_id, source_type="poi", provider="fake", source_url="https://example.test/poi", retrieved_at=datetime.now(timezone.utc), fields=poi.model_dump())
        return [poi], [ref]


@pytest.mark.asyncio
async def test_local_edit_preserves_other_days_ids_and_budget():
    first = valid_plan()
    target = first.days[1].activities[1]
    command = ModifyRequest(expected_version=1, day_index=1, activity_id=target.activity_id, keyword="博物馆", indoor_only=True)
    updated = await modify(first, command, EditProviders())
    assert updated.days[0].model_dump() == first.days[0].model_dump()
    assert updated.days[1].activities[1].activity_id == target.activity_id
    assert updated.days[1].activities[1].poi_id == "NEW"
    assert first.days[1].activities[1].poi_id != "NEW"
    assert updated.costs.estimated_max <= first.costs.estimated_max
    assert updated.validation.passed


@pytest.mark.asyncio
async def test_failed_route_leaves_original_unchanged():
    class NoRoute(EditProviders):
        async def route(self, *args): raise ValueError("offline")
    plan = valid_plan(); before = plan.model_dump_json()
    command = ModifyRequest(expected_version=1, day_index=0, activity_id=plan.days[0].activities[0].activity_id, keyword="博物馆")
    with pytest.raises(ValueError, match="未修改原方案"): await modify(plan, command, NoRoute())
    assert plan.model_dump_json() == before


@pytest.mark.asyncio
async def test_async_cost_context_is_task_local():
    from app.services.cost_tracker import set_session_context, get_session_context
    ready = asyncio.Event(); count = 0
    async def worker(uid):
        nonlocal count
        set_session_context(user_id=uid)
        count += 1
        if count == 2: ready.set()
        await ready.wait()
        await asyncio.sleep(0)
        return get_session_context()[1]
    assert await asyncio.gather(worker(1), worker(2)) == [1,2]


@pytest.mark.asyncio
async def test_v2_job_sse_replay_and_owner_isolation(client, register_user, monkeypatch):
    from app.routers import tripmind
    monkeypatch.setattr(tripmind, "jobs", tripmind.Jobs())
    async def fake_generate(request, emit):
        await emit({"type": "progress", "node": "test", "status": "complete"})
        return valid_plan()
    monkeypatch.setattr(tripmind, "generate", fake_generate)
    _, token = register_user("job_owner")
    _, other = register_user("job_other")
    headers = {"Authorization": "Bearer " + token}
    async with await client() as c:
        assert (await c.get("/api/tripmind/plans")).status_code == 401
        req = valid_plan().request.model_dump(mode="json")
        response = await c.post("/api/tripmind/jobs", headers=headers, json=req)
        assert response.status_code == 202
        job_id = response.json()["job_id"]
        assert (await c.get(f"/api/tripmind/jobs/{job_id}/events", headers={"Authorization": "Bearer " + other})).status_code == 404
        events = await c.get(f"/api/tripmind/jobs/{job_id}/events", headers=headers)
        assert '"type": "complete"' in events.text
        replay = await c.get(f"/api/tripmind/jobs/{job_id}/events", headers=headers)
        assert '"type": "complete"' in replay.text
        plans = (await c.get("/api/tripmind/plans", headers=headers)).json()
        plan_id = plans[0]["plan_id"]
        assert (await c.get(f"/api/tripmind/plans/{plan_id}", headers={"Authorization": "Bearer " + other})).status_code == 404
        assert (await c.post(f"/api/tripmind/plans/{plan_id}/restore", headers=headers, json={"expected_version": 99, "target_version": 1})).status_code == 409
        assert (await c.delete(f"/api/tripmind/plans/{plan_id}", headers=headers)).status_code == 204
