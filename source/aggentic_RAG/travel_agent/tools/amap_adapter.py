"""Amap REST adapter preserving the existing Gaode MCP tool contract."""
from datetime import datetime, timezone
import re
import asyncio
import httpx


class AmapRestAdapter:
    TOOL_NAMES = ("maps_text_search", "maps_geo", "maps_weather", "maps_direction_driving", "maps_direction_walking", "maps_direction_transit_integrated")

    def __init__(self, api_key: str, transport=None):
        self._api_key = api_key
        self._transport = transport
        self.requests = 0

    async def _get(self, path: str, params: dict) -> dict:
        if not self._api_key:
            raise ValueError("AMAP_WEB_SERVICE_KEY is not configured")
        url = "https://restapi.amap.com" + path
        for attempt in range(3):
            self.requests += 1
            transient = False
            try:
                async with httpx.AsyncClient(timeout=6, transport=self._transport) as client:
                    response = await client.get(url, params={**params, "key": self._api_key, "output": "JSON"})
                    response.raise_for_status()
                    data = response.json()
                if isinstance(data, dict) and str(data.get("status")) == "1":
                    data.update(provider="amap", retrieved_at=datetime.now(timezone.utc).isoformat(), source_url=url)
                    return data
                code = str(data.get("infocode", "unknown")) if isinstance(data, dict) else "invalid_response"
                code = code if code.isdigit() else "unknown"
                transient = code in {"10014", "10015", "10016", "10017", "10019", "10020", "10021"}
                error = RuntimeError(f"Amap service rejected the request (code {code})")
            except httpx.TimeoutException:
                transient, error = True, RuntimeError("Amap request timed out")
            except httpx.HTTPStatusError as exc:
                transient = exc.response.status_code == 429 or exc.response.status_code >= 500
                error = RuntimeError("Amap request failed; check network and service permissions")
            except (httpx.HTTPError, ValueError):
                error = RuntimeError("Amap request failed; check network and service permissions")
            if transient and attempt < 2:
                await asyncio.sleep(0.5 * 2**attempt)
                continue
            # Never propagate an HTTP exception containing the private-key URL.
            raise error from None

    @staticmethod
    def _coordinate(value: str) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"-?\d+(?:\.\d+)?,-?\d+(?:\.\d+)?", value):
            raise ValueError("Route endpoints must be verified longitude,latitude coordinates")
        lng, lat = map(float, value.split(","))
        if not (-180 <= lng <= 180 and -90 <= lat <= 90):
            raise ValueError("Invalid route coordinate")
        return value

    async def call_tool(self, name: str, arguments: dict) -> dict:
        if name == "maps_text_search":
            keywords = str(arguments.get("keywords", "")).strip()
            if not keywords:
                raise ValueError("POI keywords are required")
            params = {"keywords": keywords, "offset": 10, "page": 1, "extensions": "all"}
            if arguments.get("city"):
                params.update(city=arguments["city"], citylimit="true")
            if arguments.get("types"):
                params["types"] = arguments["types"]
            return await self._get("/v3/place/text", params)
        if name == "maps_geo":
            if not arguments.get("address"):
                raise ValueError("Geocoding address is required")
            params = {"address": arguments["address"]}
            if arguments.get("city"):
                params["city"] = arguments["city"]
            return await self._get("/v3/geocode/geo", params)
        if name == "maps_weather":
            city = str(arguments.get("city", "")).strip()
            if not city:
                raise ValueError("Weather city is required")
            adcode = city
            if not city.isdigit():
                geo = await self._get("/v3/geocode/geo", {"address": city})
                geocodes = geo.get("geocodes") or []
                if not geocodes or not geocodes[0].get("adcode"):
                    raise ValueError("No verified city code was returned")
                adcode = geocodes[0]["adcode"]
            data = await self._get("/v3/weather/weatherInfo", {"city": adcode, "extensions": "all"})
            regions = data.get("forecasts") or []
            data["forecast_regions"] = regions
            data["forecasts"] = [dict(day) for region in regions for day in (region.get("casts") or [])]
            data["forecast_scope"] = "Only dates explicitly returned in forecasts are supported; no forecast is supplied for other dates."
            return data
        if name in {"maps_direction_driving", "maps_direction_walking"}:
            origin = self._coordinate(arguments.get("origin"))
            destination = self._coordinate(arguments.get("destination"))
            mode = "driving" if name.endswith("driving") else "walking"
            return await self._get(f"/v3/direction/{mode}", {"origin": origin, "destination": destination})
        if name == "maps_direction_transit_integrated":
            origin = self._coordinate(arguments.get("origin"))
            destination = self._coordinate(arguments.get("destination"))
            if not arguments.get("city"):
                raise ValueError("Transit city is required")
            return await self._get("/v3/direction/transit/integrated", {"origin": origin, "destination": destination, "city": arguments["city"], "strategy": 0})
        raise ValueError("Unsupported Amap tool")

    async def list_tools(self):
        return [{"name": name} for name in self.TOOL_NAMES]

    async def close(self):
        pass
