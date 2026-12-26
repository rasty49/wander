"""Daily weather from Open-Meteo. No key needed, free for non-commercial use, CC BY 4.0."""

from __future__ import annotations

import time
from collections.abc import Sequence
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

from wander.geo import Point

URL = "https://api.open-meteo.com/v1/forecast"
ATTRIBUTION = "Weather: Open-Meteo.com, CC BY 4.0"
HOURS = range(9, 19)
"""Hours of the day that matter for a trip."""


class Weather(BaseModel):
    """Forecast for the daytime. All values are ``None`` if there is no forecast."""

    model_config = ConfigDict(frozen=True)

    available: bool = False
    label: str = "No forecast yet"
    temperature_max: float | None = None
    temperature_min: float | None = None
    rain_probability: int | None = None
    """Highest hourly probability in per cent."""
    rain_mm: float | None = None
    wind_kmh: float | None = None
    source: str = ATTRIBUTION

    @property
    def wet(self) -> bool:
        return (self.rain_mm or 0) >= 1.0 and (self.rain_probability or 0) >= 50


class WeatherService:
    """Asks once for many places and remembers the answer for an hour."""

    def __init__(self, client: httpx.AsyncClient, *, lifetime: float = 3600) -> None:
        self._client = client
        self._lifetime = lifetime
        self._cache: dict[tuple[date, tuple[Point, ...]], tuple[float, list[Weather]]] = {}

    async def forecast(self, day: date, places: Sequence[Point]) -> list[Weather]:
        """One entry per place. If the service fails, every entry says "unavailable"."""
        key = (day, tuple(places))
        known = self._cache.get(key)
        if known and time.monotonic() - known[0] < self._lifetime:
            return known[1]
        try:
            reply = await self._client.get(
                URL,
                params={
                    "latitude": ",".join(f"{lat:.2f}" for lat, _ in places),
                    "longitude": ",".join(f"{lon:.2f}" for _, lon in places),
                    "hourly": "temperature_2m,precipitation_probability,precipitation,"
                    "weather_code,wind_speed_10m",
                    "timezone": "Europe/Berlin",
                    "start_date": day.isoformat(),
                    "end_date": day.isoformat(),
                },
                timeout=8,
            )
            reply.raise_for_status()
            data = reply.json()
            answers = [_parse(item) for item in (data if isinstance(data, list) else [data])]
            if len(answers) != len(places):
                raise ValueError("unexpected number of places")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            # Too far ahead, or offline. The trip still works without a forecast.
            return [Weather() for _ in places]
        self._cache[key] = (time.monotonic(), answers)
        return answers


def _parse(item: dict[str, Any]) -> Weather:
    hourly = item["hourly"]

    def values(name: str) -> list[float]:
        return [hourly[name][hour] for hour in HOURS if hourly[name][hour] is not None]

    temperature, code = values("temperature_2m"), values("weather_code")
    if not temperature or not code:
        return Weather()
    probability, rain = values("precipitation_probability"), values("precipitation")
    return Weather(
        available=True,
        label=_label(int(max(code, key=lambda value: (code.count(value), value)))),
        temperature_max=max(temperature),
        temperature_min=min(temperature),
        rain_probability=int(max(probability)) if probability else None,
        rain_mm=round(sum(rain), 1),
        wind_kmh=max(values("wind_speed_10m"), default=None),
    )


def _label(code: int) -> str:
    """WMO weather codes, grouped."""
    for limit, text in (
        (0, "Clear"),
        (2, "Partly cloudy"),
        (3, "Cloudy"),
        (48, "Fog"),
        (57, "Drizzle"),
        (67, "Rain"),
        (77, "Snow"),
        (82, "Showers"),
        (86, "Snow showers"),
    ):
        if code <= limit:
            return text
    return "Thunderstorms"
