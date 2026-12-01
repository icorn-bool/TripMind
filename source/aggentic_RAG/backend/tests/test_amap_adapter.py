import httpx
import pytest
from travel_agent.tools.amap_adapter import AmapRestAdapter


@pytest.mark.asyncio
async def test_weather_uses_verified_adcode_and_retains_forecast_dates():
    paths = []
    def respond(request):
        paths.append(request.url.path)
        if request.url.path.endswith("geo"):
            return httpx.Response(200, json={"status": "1", "geocodes": [{"adcode": "330100"}]})
        assert request.url.params["city"] == "330100"
        return httpx.Response(200, json={"status": "1", "forecasts": [{"casts": [{"date": "2026-10-26", "dayweather": "晴"}]}]})
    adapter = AmapRestAdapter("secret-test-key", httpx.MockTransport(respond))
    result = await adapter.call_tool("maps_weather", {"city": "杭州"})
    assert result["forecasts"] == [{"date": "2026-10-26", "dayweather": "晴"}]
    assert result["provider"] == "amap"
    assert "key=" not in result["source_url"]
    assert "other dates" in result["forecast_scope"]
    assert paths == ["/v3/geocode/geo", "/v3/weather/weatherInfo"]


@pytest.mark.asyncio
async def test_http_error_does_not_expose_key():
    adapter = AmapRestAdapter("secret-test-key", httpx.MockTransport(lambda req: httpx.Response(403)))
    with pytest.raises(RuntimeError) as caught:
        await adapter.call_tool("maps_text_search", {"keywords": "西湖"})
    assert "secret-test-key" not in str(caught.value)
    assert "https://" not in str(caught.value)


@pytest.mark.asyncio
async def test_quota_error_is_not_reported_as_success():
    adapter = AmapRestAdapter("key", httpx.MockTransport(lambda req: httpx.Response(200, json={"status": "0", "infocode": "10003"})))
    with pytest.raises(RuntimeError, match="10003"):
        await adapter.call_tool("maps_text_search", {"keywords": "西湖"})


@pytest.mark.asyncio
async def test_route_requires_verified_coordinates():
    def no_network(request):
        raise AssertionError("Invalid coordinates must not reach the API")
    adapter = AmapRestAdapter("key", httpx.MockTransport(no_network))
    with pytest.raises(ValueError):
        await adapter.call_tool("maps_direction_driving", {"origin": "杭州", "destination": "120.1,30.2"})
    with pytest.raises(ValueError):
        await adapter.call_tool("maps_direction_driving", {"origin": "999,30", "destination": "120.1,30.2"})
