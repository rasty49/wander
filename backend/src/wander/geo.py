"""Distances, rough travel times and daylight. Works offline."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
Point = tuple[float, float]
"""Latitude and longitude."""

DETOUR = 1.3
"""Streets are longer than a straight line."""
WALKING_KMH = 4.5


def distance_km(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371 * math.asin(math.sqrt(h))


def walking_minutes(a: Point, b: Point) -> int:
    """Estimated walking time. Hills and closed gates are not considered."""
    return math.ceil(distance_km(a, b) * DETOUR / WALKING_KMH * 60)


class TravelEstimator(Protocol):
    """Guesses travel times without asking a server, to shortlist destinations.

    A provider with a reachability search, such as Transitous, can replace the guess.
    """

    def minutes(self, origin: Point, destination: Point) -> int: ...


class StraightLineEstimator:
    """A fixed part for getting to the train and changing, plus time per kilometre.

    Set from a few live connections from Bochum (see ``docs/planning.md``). The result only
    ranks ideas. Real connections are always looked up before a trip is shown.
    """

    FIXED, PER_KM = 22.0, 1.7

    def minutes(self, origin: Point, destination: Point) -> int:
        return round(self.FIXED + self.PER_KM * distance_km(origin, destination))


def daylight(day: date, where: Point) -> tuple[datetime, datetime]:
    """Sunrise and sunset in German time, accurate to a few minutes.

    Uses the sunrise equation. It is not valid near the poles.
    """
    lat, lon = where
    days = (day - date(2000, 1, 1)).days + 0.0008 - lon / 360
    anomaly = math.radians((357.5291 + 0.98560028 * days) % 360)
    centre = (
        1.9148 * math.sin(anomaly) + 0.02 * math.sin(2 * anomaly) + 0.0003 * math.sin(3 * anomaly)
    )
    ecliptic = math.radians((math.degrees(anomaly) + centre + 180 + 102.9372) % 360)
    noon = days + 0.0053 * math.sin(anomaly) - 0.0069 * math.sin(2 * ecliptic)
    tilt = math.asin(math.sin(ecliptic) * math.sin(math.radians(23.4397)))
    phi = math.radians(lat)
    angle = math.degrees(
        math.acos(
            (math.sin(math.radians(-0.833)) - math.sin(phi) * math.sin(tilt))
            / (math.cos(phi) * math.cos(tilt))
        )
    )
    base = datetime.combine(date(2000, 1, 1), time(12), tzinfo=UTC)
    rise, fall = (base + timedelta(days=noon + sign * angle / 360) for sign in (-1, 1))
    return rise.astimezone(BERLIN), fall.astimezone(BERLIN)
