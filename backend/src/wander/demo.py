"""Demo mode: invented connections and weather, so that Wander runs offline.

The places, opening times and prices are the real catalogue. Every connection says that it
is invented, and the web app shows a banner. Nobody should travel with these times.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from wander.geo import BERLIN, Point, StraightLineEstimator, distance_km
from wander.requests import Origin
from wander.timing import span
from wander.transit import Ride, RideLeg
from wander.weather import Weather

SOURCE = "Invented demo connection. Do not travel with it."
WEATHER_SOURCE = "Weather: invented for the demo"
EVERY = 30
WALK = 6
CHANGE = 7

STOPS = {
    "Aachen Hbf": (50.7678, 6.0914),
    "Bielefeld Hbf": (52.0291, 8.5328),
    "Bochum Hbf": (51.4787, 7.2232),
    "Bonn Hbf": (50.7320, 7.0971),
    "Dortmund Hbf": (51.5178, 7.4593),
    "Duisburg Hbf": (51.4301, 6.7758),
    "Düsseldorf Hbf": (51.2199, 6.7943),
    "Essen Hbf": (51.4513, 7.0147),
    "Köln Hbf": (50.9430, 6.9589),
    "Münster Hbf": (51.9566, 7.6349),
    "Siegen Hbf": (50.8754, 8.0163),
    "Wuppertal Hbf": (51.2543, 7.1500),
}


class DemoGateway:
    """A train every half hour from anywhere to anywhere."""

    def __init__(self, *, delay_seconds: float = 0) -> None:
        self._delay = delay_seconds
        """Pretends to wait for a provider. Used by the latency benchmark."""

    async def stops(self, query: str) -> list[Origin]:
        return [
            Origin(stop_id=f"demo:{name}", name=name, lat=lat, lon=lon)
            for name, (lat, lon) in STOPS.items()
            if query.casefold() in name.casefold()
        ]

    async def rides(
        self,
        start: Origin | Point,
        end: Origin | Point,
        *,
        when: datetime,
        arrive_by: bool = False,
        local_only: bool = True,
    ) -> list[Ride]:
        with span("transit"):
            await asyncio.sleep(self._delay)
        a, b = (place.point if isinstance(place, Origin) else place for place in (start, end))
        names = [place.name if isinstance(place, Origin) else "" for place in (start, end)]
        duration = StraightLineEstimator().minutes(a, b)
        latest = when - timedelta(minutes=duration) if arrive_by else when + timedelta(hours=2)
        moment = when.replace(minute=0, second=0, microsecond=0) - timedelta(hours=8)
        rides = []
        while moment <= latest:
            if arrive_by or moment >= when:
                rides.append(_ride(a, b, names, moment, duration))
            moment += timedelta(minutes=EVERY)
        return rides[-3:] if arrive_by else rides[:3]


def _ride(a: Point, b: Point, names: list[str], depart: datetime, duration: int) -> Ride:
    """A train, a local bus and a short walk. The walk is at the end that is no station."""
    to_place = not names[1]
    station = min(STOPS, key=lambda name: distance_km(STOPS[name], b if to_place else a))
    middle = _between(a, b, 0.8 if to_place else 0.2)
    riding = duration - WALK - CHANGE
    train = max(5, round(riding * 0.75))
    bus = max(3, riding - train)
    near, stop = f"{station} (demo)", "Demo stop"
    steps = [
        ("ride", "Demo train", "regional_rail", names[0] or near, near, train, (a, middle)),
        ("ride", "Demo bus", "bus", near, stop, bus, (middle, b)),
        ("walk", None, None, stop, names[1] or "Destination", WALK, (b, b)),
    ]
    if not to_place:
        steps = [
            ("walk", None, None, "Start", stop, WALK, (a, a)),
            ("ride", "Demo bus", "bus", stop, near, bus, (a, middle)),
            ("ride", "Demo train", "regional_rail", near, names[1], train, (middle, b)),
        ]
    legs, now, ridden = [], depart, False
    for kind, line, mode, origin, target, minutes, (from_, to) in steps:
        if kind == "ride" and ridden:
            now += timedelta(minutes=CHANGE)
        ridden = ridden or kind == "ride"
        legs.append(
            RideLeg.model_validate(
                {
                    "kind": kind,
                    "line": line,
                    "mode": mode,
                    "direction": target if kind == "ride" else None,
                    "start_name": origin,
                    "end_name": target,
                    "depart": now,
                    "arrive": now + timedelta(minutes=minutes),
                    "path": tuple(_between(from_, to, step / 4) for step in range(5)),
                }
            )
        )
        now += timedelta(minutes=minutes)
    return Ride(
        legs=tuple(legs),
        depart=depart,
        arrive=now,
        transfers=1,
        ticket="eligible",
        ticket_reason="Invented local transport",
        shortest_change_minutes=CHANGE,
        source=SOURCE,
        checked_at=datetime.now(BERLIN),
    )


def _between(a: Point, b: Point, share: float) -> Point:
    return a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share


class DemoWeather:
    """The same invented forecast every time: drier towards the south."""

    async def forecast(self, day: date, places: Sequence[Point]) -> list[Weather]:
        return [
            Weather(
                available=True,
                label="Showers" if lat > 51.6 else "Partly cloudy" if lat > 51 else "Clear",
                temperature_max=9,
                temperature_min=4,
                rain_probability=60 if lat > 51.6 else 25 if lat > 51 else 5,
                rain_mm=2.5 if lat > 51.6 else 0,
                wind_kmh=14,
                source=WEATHER_SOURCE,
            )
            for lat, _ in places
        ]
