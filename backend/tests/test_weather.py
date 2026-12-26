from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest

from wander.weather import Weather, WeatherService

DAY = date(2027, 1, 2)
PLACES = [(51.48, 7.22), (50.55, 6.24)]


def answer(rain: float = 0.0, probability: int | None = 10, code: int = 3) -> dict[str, Any]:
    """SYNTHETIC reply in the format of Open-Meteo. Night values are extreme on purpose."""
    day = [99.0] * 9 + [4.0] * 10 + [99.0] * 5
    return {
        "hourly": {
            "temperature_2m": day,
            "precipitation_probability": [probability] * 24,
            "precipitation": [rain] * 24,
            "weather_code": [code] * 24,
            "wind_speed_10m": [12.0] * 24,
        }
    }


def service(*replies: httpx.Response) -> tuple[WeatherService, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(replies)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return queue.pop(0)

    return WeatherService(httpx.AsyncClient(transport=httpx.MockTransport(handle))), seen


async def test_one_request_for_all_places_then_from_memory() -> None:
    weather, seen = service(
        httpx.Response(200, json=[answer(), answer(rain=0.5, probability=80, code=61)])
    )
    dry, wet = await weather.forecast(DAY, PLACES)
    assert await weather.forecast(DAY, PLACES) == [dry, wet]
    assert len(seen) == 1
    assert seen[0].url.params["latitude"] == "51.48,50.55"
    assert (dry.label, dry.temperature_max, dry.wet) == ("Cloudy", 4.0, False)
    assert (wet.label, wet.rain_mm, wet.wet) == ("Rain", 5.0, True)


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(400, json={"error": True, "reason": "date out of range"}),
        httpx.Response(200, json=[answer()]),  # one place is missing
        httpx.Response(200, json={"unexpected": 1}),
        httpx.Response(200, text="not json"),
    ],
)
async def test_failure_means_unavailable_and_is_not_remembered(reply: httpx.Response) -> None:
    weather, _ = service(reply, httpx.Response(200, json=[answer(), answer()]))
    assert await weather.forecast(DAY, PLACES) == [Weather(), Weather()]
    assert all(item.available for item in await weather.forecast(DAY, PLACES))
