"""An invented town and an invented railway. SYNTHETIC, for tests only."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from wander.catalogue import Destination
from wander.geo import BERLIN, Point
from wander.requests import Origin, TripRequest
from wander.transit import Ride, RideLeg, TransitUnavailable

SATURDAY = date(2027, 1, 2)
HOME = Origin(stop_id="de:1", name="Home Hbf", lat=51.48, lon=7.22)


def attraction(name: str, **values: Any) -> dict[str, Any]:
    return {
        "id": name,
        "name": name.title(),
        "lat": 51.50,
        "lon": 7.10,
        "interests": ["history"],
        "indoor": True,
        "visit_minutes": 60,
        "summary": "An invented place for tests.",
        "opening": hours("10:00", "17:00"),
        "price": {"status": "paid", "adult_cents": 1000, "student_cents": 600},
        "sources": [
            {"url": "https://example.org", "covers": ["opening", "price"], "checked": "2026-12-26"}
        ],
    } | values


def hours(opens: str, closes: str, **values: Any) -> dict[str, Any]:
    week = {day: [[opens, closes]] for day in ("tue", "wed", "thu", "fri", "sat", "sun")}
    return {
        "status": "hours",
        "seasons": [{"start": "01-01", "end": "12-31", "hours": week}],
    } | values


def town(*attractions: dict[str, Any], **values: Any) -> Destination:
    return Destination.model_validate(
        {
            "id": "town",
            "name": "Testtown",
            "city": "Testtown",
            "category": "old_town",
            "lat": 51.50,
            "lon": 7.10,
            "tagline": "A town for tests",
            "summary": "This town exists only so that the tests have somewhere to go.",
            "attractions": list(attractions) or [attraction("museum")],
        }
        | values
    )


def trip_request(**values: Any) -> TripRequest:
    return TripRequest.model_validate(
        {
            "origin": HOME,
            "day": SATURDAY,
            "depart": "08:00",
            "return_by": "21:00",
            "budget_cents": 2500,
            "student": True,
        }
        | values
    )


def at(clock: str, day: date = SATURDAY) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), tzinfo=BERLIN)


def ride(depart: datetime, minutes: int = 40, **values: Any) -> Ride:
    arrive = depart + timedelta(minutes=minutes)
    leg = RideLeg(
        kind="ride", line="RE1", start_name="A", end_name="B", depart=depart, arrive=arrive
    )
    return Ride.model_validate(
        {
            "legs": (leg,),
            "depart": depart,
            "arrive": arrive,
            "transfers": 0,
            "ticket": "eligible",
            "ticket_reason": "regional train",
            "source": "invented",
            "checked_at": depart,
        }
        | values
    )


class Railway:
    """A train every 30 minutes from ``first`` to ``last``, 40 minutes each way."""

    def __init__(
        self, first: str = "05:00", last: str = "23:00", *, day: date = SATURDAY, **ride_values: Any
    ) -> None:
        self.first, self.last, self.values = at(first, day), at(last, day), ride_values
        self.requests: list[tuple[str, datetime, bool]] = []
        self.offline = False

    async def stops(self, query: str) -> list[Origin]:
        if self.offline:
            raise TransitUnavailable("offline")
        return [HOME] if query.lower() in HOME.name.lower() else []

    async def rides(
        self,
        start: Origin | Point,
        end: Origin | Point,
        *,
        when: datetime,
        arrive_by: bool = False,
        local_only: bool = True,
    ) -> list[Ride]:
        if self.offline:
            raise TransitUnavailable("offline")
        self.requests.append(("out" if isinstance(start, Origin) else "back", when, arrive_by))
        found, moment = [], self.first
        while moment <= self.last:
            found.append(ride(moment, **self.values))
            moment += timedelta(minutes=30)
        if arrive_by:
            return [item for item in found if item.arrive <= when][-3:]
        return [item for item in found if item.depart >= when][:3]
