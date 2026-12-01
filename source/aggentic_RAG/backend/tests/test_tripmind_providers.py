from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from langchain_core.documents import Document
from travel_agent.tripmind.models import TravelRequest, Poi
from travel_agent.tripmind.providers import Providers
from travel_agent.tripmind.workflow import LLM, Advice


class Adapter:
    def __init__(self, fail=False, empty=False): self.calls = 0; self.fail = fail; self.empty = empty
    async def call_tool(self, name, arguments):
        self.calls += 1
        if self.fail: raise RuntimeError("secret-key-in-upstream-url")
        base = {"status":"1","retrieved_at":datetime.now(timezone.utc).isoformat(),"source_url":"https://restapi.amap.com/test"}
        if name == "maps_text_search":
            n = self.calls*10
            base["pois"] = [] if self.empty else [{"id":f"P{n+i}","name":f"博物馆{i}","location":f"120.{i},30.1","cityname":"杭州市","typecode":"140100","address":"街道"} for i in range(6)] + [
                {"id":"bad","name":"博物馆停车场","location":"120.1,30.1","cityname":"杭州市","typecode":"110000"},
                {"id":"foreign","name":"别处博物馆","location":"120.1,30.1","cityname":"上海市","typecode":"140100"}]
        elif name == "maps_weather": base["forecasts"] = [{"date":"2030-05-01","dayweather":"晴"}]
        else: base["route"] = {} if self.empty else {"paths":[{"duration":"121","distance":"155"}],"transits":[{"duration":"121","distance":"155"}]}
        return base


def req(**values):
    return TravelRequest.model_validate({"destination":"杭州","start_date":"2030-05-01","end_date":"2030-05-02","budget":"2000", **values})


@pytest.mark.asyncio
async def test_filter_city_cache_and_call_limit():
    adapter = Adapter(); provider = Providers(adapter)
    pois, refs = await provider.search("杭州", "博物馆", True)
    assert len(pois) == 6 and all(p.indoor for p in pois)
    assert all(p.poi_id not in {"bad","foreign"} for p in pois)
    await provider.search("杭州", "博物馆", True)
    assert adapter.calls == 1
    provider.calls = 32
    result = await provider.call("maps_geo", address="另一处")
    assert result.status == "error" and adapter.calls == 1


@pytest.mark.asyncio
async def test_provider_errors_are_redacted_and_weather_is_not_fabricated():
    provider = Providers(Adapter(fail=True))
    result = await provider.call("maps_weather", city="杭州")
    assert result.status == "unavailable" and "secret-key" not in result.model_dump_json()
    forecasts, references, warnings = await provider.weather(req())
    assert forecasts == {} and references == [] and warnings


@pytest.mark.asyncio
async def test_attractions_require_enough_real_pois():
    provider = Providers(Adapter())
    pois, refs = await provider.attractions(req())
    assert len(pois) >= 4 and len({p.poi_id for p in pois}) == len(pois)
    with pytest.raises(ValueError, match="少于所需"):
        await Providers(Adapter(empty=True)).attractions(req())


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["walking","driving","transit"])
async def test_route_duration_and_source(mode):
    a=Poi(poi_id="A",name="甲",longitude=120,latitude=30,source_id="a")
    b=Poi(poi_id="B",name="乙",longitude=120.1,latitude=30.1,source_id="b")
    transfer, ref = await Providers(Adapter()).route(a,b,req(transport=mode))
    assert transfer.duration_minutes == 3
    assert ref.fields["from_poi_id"] == "A" and transfer.source_id == ref.source_id
    with pytest.raises(ValueError, match="可用路线"):
        await Providers(Adapter(empty=True)).route(a,b,req(transport=mode))


@pytest.mark.asyncio
async def test_city_filtered_rag_retains_source_and_handles_absence(monkeypatch):
    from travel_agent.tools import rag_tool
    def search(query, k, filter):
        assert filter == {"$and":[{"city":"杭州"},{"knowledge_type":"travel_guide"}]}
        return [(Document(page_content="杭州游览资料", metadata={"source":"03_杭州西湖攻略.md","chunk_id":"chunk-a","title":"西湖"}), 0.2)]
    monkeypatch.setattr(rag_tool, "get_rag_instance", lambda: SimpleNamespace(vector_store=SimpleNamespace(similarity_search_with_score=search)))
    refs = await Providers(Adapter()).knowledge("杭州市")
    assert refs[0].source_type == "local_guide" and "publication" not in refs[0].source_url
    monkeypatch.setattr(rag_tool, "get_rag_instance", lambda: SimpleNamespace(vector_store=None))
    assert await Providers(Adapter()).knowledge("杭州") == []


@pytest.mark.asyncio
async def test_llm_budget_and_usage_tracking(monkeypatch):
    from app.services import model_config_service
    class Stub:
        def with_structured_output(self, schema, **kwargs): self.schema=schema; return self
        async def ainvoke(self, messages, **kwargs):
            assert kwargs["max_tokens"] == 6000
            return {"parsed":Advice(recommendations=["测试建议"]),"raw":SimpleNamespace(usage_metadata={"input_tokens":3,"output_tokens":2})}
    monkeypatch.setattr(model_config_service,"get_llm_for_module",lambda name:Stub())
    llm=LLM(); result=await llm.ask("weather",Advice,{})
    assert result.recommendations and llm.metrics[0]["input_tokens"] == 3
    llm.calls=8
    with pytest.raises(ValueError,match="上限"): await llm.ask("weather",Advice,{})


@pytest.mark.asyncio
async def test_model_update_requires_admin(client,register_user):
    _, token=register_user("normal_config_user")
    async with await client() as c:
        body={"models":{"planner":{"model":"deepseek-flash"}}}
        assert (await c.put("/api/config/models",json=body)).status_code == 401
        assert (await c.put("/api/config/models",json=body,headers={"Authorization":"Bearer "+token})).status_code == 403
