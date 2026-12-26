"""The only door to live transport. Everything else in Wander uses these small types.

``VrrGateway`` uses TransitCore. A gateway for another provider needs the same two methods.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError
from transitcore import TransitClient
from transitcore.errors import TransitError
from transitcore.models import GeoPoint, Journey, Leg, Stop, TimeStatus

from wander.geo import BERLIN, Point
from wander.requests import Origin
from wander.timing import span


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class TransitUnavailable(Exception):
    """The provider did not answer. This is not the same as "no connection exists"."""


class RideLeg(_Model):
    kind: Literal["walk", "ride"]
    line: str | None = None
    mode: str | None = None
    direction: str | None = None
    start_name: str
    end_name: str
    depart: datetime
    arrive: datetime
    live: bool = False
    """True if the provider sent a live estimate. Otherwise only the timetable is known."""
    delay_minutes: int | None = None
    platform: str | None = None
    distance_m: int | None = None
    notices: tuple[str, ...] = ()
    path: tuple[Point, ...] = ()
    """Known stops along the way, for drawing. The real track runs differently in between."""


class Ride(_Model):
    """A complete connection from door to door."""

    legs: tuple[RideLeg, ...]
    depart: datetime
    arrive: datetime
    transfers: int
    ticket: Literal["eligible", "not_eligible", "unknown"]
    """Is the Deutschlandticket valid on every leg?"""
    ticket_reason: str
    shortest_change_minutes: int | None = None
    source: str
    """Attribution of the timetable data."""
    checked_at: datetime

    @property
    def minutes(self) -> int:
        return round((self.arrive - self.depart).total_seconds() / 60)


class TransitGateway(Protocol):
    async def stops(self, query: str) -> list[Origin]: ...

    async def rides(
        self,
        start: Origin | Point,
        end: Origin | Point,
        *,
        when: datetime,
        arrive_by: bool = False,
        local_only: bool = True,
    ) -> list[Ride]: ...


class VrrGateway:
    """Asks VRR through TransitCore, one user request at a time."""

    def __init__(self, client: TransitClient) -> None:
        self._client = client

    async def stops(self, query: str) -> list[Origin]:
        try:
            found = await self._client.search_stations(query, limit=6)
        except TransitError as error:
            raise TransitUnavailable(str(error)) from error
        return [origin for stop in found if (origin := _origin(stop)) is not None]

    async def rides(
        self,
        start: Origin | Point,
        end: Origin | Point,
        *,
        when: datetime,
        arrive_by: bool = False,
        local_only: bool = True,
    ) -> list[Ride]:
        """Usable connections. Cancelled ones and broken changes are left out.

        With ``local_only`` the first question is for connections that clearly accept the
        Deutschlandticket. If there are none, others are returned with their honest verdict.
        """
        try:
            for strict in (True, False) if local_only else (False,):
                with span("transit"):
                    journeys = await self._client.journeys(
                        _place(start),
                        _place(end),
                        when=when,
                        arrive_by=arrive_by,
                        limit=3,
                        deutschlandticket_only=strict,
                    )
                rides = _usable(journeys)
                if rides:
                    return rides
        except TransitError as error:
            raise TransitUnavailable(str(error)) from error
        return []


def _origin(stop: Stop) -> Origin | None:
    """``None`` for a stop outside Germany or without a position. It must not hide the others."""
    if stop.location is None:
        return None
    try:
        return Origin(stop_id=stop.id, name=stop.name, lat=stop.location.lat, lon=stop.location.lon)
    except ValidationError:
        return None


def _place(place: Origin | Point) -> str | GeoPoint:
    return place.stop_id if isinstance(place, Origin) else GeoPoint(lat=place[0], lon=place[1])


def _usable(journeys: list[Journey]) -> list[Ride]:
    rides: list[Ride] = []
    for journey in journeys:
        if journey.cancelled or journey.has_missed_connection:
            continue
        ride = to_ride(journey)
        if ride and all(ride.legs != other.legs for other in rides):
            rides.append(ride)
    return rides


def to_ride(journey: Journey) -> Ride | None:
    """``None`` if the provider left out a time. Such a journey cannot be trusted."""
    legs = [_leg(leg) for leg in journey.legs]
    if any(leg is None for leg in legs):
        return None
    known = tuple(leg for leg in legs if leg is not None)
    return Ride(
        legs=known,
        depart=known[0].depart,
        arrive=known[-1].arrive,
        transfers=journey.transfers,
        ticket=journey.deutschlandticket.status.value,
        ticket_reason=journey.deutschlandticket.reason,
        shortest_change_minutes=_shortest_change(known),
        source=journey.provenance.attribution,
        checked_at=journey.provenance.observed_at.astimezone(BERLIN),
    )


def _leg(leg: Leg) -> RideLeg | None:
    departure, arrival = leg.origin.departure, leg.destination.arrival
    if departure is None or arrival is None:
        return None
    live = departure.status in (TimeStatus.PREDICTED, TimeStatus.ACTUAL)
    delay = departure.delay
    return RideLeg(
        kind="walk" if leg.is_walk else "ride",
        line=leg.line.name if leg.line else None,
        mode=leg.line.mode.value if leg.line else None,
        direction=leg.direction,
        start_name=leg.origin.stop.name,
        end_name=leg.destination.stop.name,
        depart=departure.expected.astimezone(BERLIN),
        arrive=arrival.expected.astimezone(BERLIN),
        live=live and not leg.is_walk,
        delay_minutes=round(delay.total_seconds() / 60) if delay is not None else None,
        platform=_platform(leg.origin.platform or leg.origin.planned_platform),
        distance_m=round(leg.distance_m) if leg.distance_m is not None else None,
        path=tuple(
            (stop.location.lat, stop.location.lon)
            for stop in (
                leg.origin.stop,
                *(call.stop for call in leg.intermediate_stops),
                leg.destination.stop,
            )
            if stop.location is not None
        ),
        notices=tuple(dict.fromkeys(item.title for item in leg.disruptions))[:3],
    )


def _platform(name: str | None) -> str | None:
    """VRR mixes "1" and "Gleis 1". The app adds its own word for platform."""
    return name.removeprefix("Gleis ").removeprefix("Bstg. ") if name else None


def _shortest_change(legs: tuple[RideLeg, ...]) -> int | None:
    """Spare minutes at the tightest change, after any walk between the two vehicles."""
    spare: list[int] = []
    previous: RideLeg | None = None
    walked = 0.0
    for leg in legs:
        if leg.kind == "walk":
            walked += (leg.arrive - leg.depart).total_seconds()
            continue
        if previous is not None:
            wait = (leg.depart - previous.arrive).total_seconds() - walked
            spare.append(int(wait // 60))
        previous, walked = leg, 0.0
    return min(spare, default=None)
