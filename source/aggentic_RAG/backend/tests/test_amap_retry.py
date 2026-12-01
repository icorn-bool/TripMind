import httpx
import pytest
from travel_agent.tools.amap_adapter import AmapRestAdapter


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["10020", "10021", "10016", "429", "503", "timeout"])
async def test_transient_failures_have_bounded_backoff_and_recover(monkeypatch, failure):
    delays = []
    async def sleep(delay): delays.append(delay)
    monkeypatch.setattr("travel_agent.tools.amap_adapter.asyncio.sleep", sleep)
    requests = []
    def respond(request):
        requests.append(request)
        if len(requests) < 3:
            if failure == "timeout": raise httpx.ReadTimeout("secret-key-url", request=request)
            if failure in {"429", "503"}: return httpx.Response(int(failure))
            return httpx.Response(200, json={"status": "0", "infocode": failure})
        return httpx.Response(200, json={"status": "1", "pois": []})
    adapter = AmapRestAdapter("secret-key", httpx.MockTransport(respond))
    result = await adapter.call_tool("maps_text_search", {"keywords": "西湖"})
    assert result["status"] == "1" and adapter.requests == 3
    assert delays == [0.5, 1.0]
    assert "secret-key" not in str(result)


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["10001", "10003", "10009"])
async def test_key_permission_and_daily_quota_errors_are_not_retried(code):
    adapter = AmapRestAdapter("secret-key", httpx.MockTransport(lambda req: httpx.Response(200, json={"status": "0", "infocode": code})))
    with pytest.raises(RuntimeError, match=code):
        await adapter.call_tool("maps_text_search", {"keywords": "西湖"})
    assert adapter.requests == 1


@pytest.mark.asyncio
async def test_repeated_transient_error_stops_at_three_attempts(monkeypatch):
    async def sleep(delay): pass
    monkeypatch.setattr("travel_agent.tools.amap_adapter.asyncio.sleep", sleep)
    adapter = AmapRestAdapter("secret-key", httpx.MockTransport(lambda req: httpx.Response(503)))
    with pytest.raises(RuntimeError) as error:
        await adapter.call_tool("maps_text_search", {"keywords": "西湖"})
    assert adapter.requests == 3 and "secret-key" not in str(error.value)
