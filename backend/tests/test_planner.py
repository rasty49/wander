from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from tests.fakes import Railway, at, attraction, hours, ride, town, trip_request
from wander.catalogue import Destination
from wander.planner import RETURN_BUFFER, NoTrip, Trip, plan_trip
from wander.weather import Weather

RAIN = Weather(available=True, label="Rain", rain_mm=8, rain_probability=90)


async def plan(
    place: Destination | None = None,
    railway: Railway | None = None,
    weather: Weather | None = None,
    **values: Any,
) -> Trip:
    return await plan_trip(
        place or town(), trip_request(**values), weather or Weather(), railway or Railway()
    )


def check(trip: Trip, **values: Any) -> None:
    """Every promise a plan makes, checked without using the planner's own numbers."""
    request = trip_request(**values)
    assert trip.outbound.depart >= request.earliest_departure
    assert trip.homebound.arrive <= request.latest_return
    now = trip.outbound.arrive
    for stay in trip.stays:
        assert stay.start >= now + timedelta(minutes=stay.walk_minutes)
        assert stay.end - stay.start == timedelta(minutes=stay.attraction.visit_minutes)
        now = stay.end
    leave = trip.homebound.depart
    assert leave >= now + timedelta(minutes=trip.walk_back_minutes + RETURN_BUFFER)
    paid = sum(stay.cost_cents for stay in trip.stays)
    assert paid == trip.costs.admissions_cents <= request.budget_cents
    times = trip.times
    assert times.free_minutes >= 0
    assert times.total_minutes == (
        times.travel_minutes + times.visiting_minutes + times.walking_minutes + times.free_minutes
    )


async def test_complete_day() -> None:
    place = town(
        attraction("museum"),
        attraction("church", lat=51.504, price={"status": "free"}, visit_minutes=30),
    )
    trip = await plan(place)
    check(trip)
    assert {stay.attraction.id for stay in trip.stays} == {"museum", "church"}
    assert trip.costs.transport == "covered"
    assert trip.costs.complete
    assert trip.costs.left_cents == 1900
    assert trip.proven_best


async def test_leaves_later_when_everything_is_still_closed() -> None:
    trip = await plan()
    assert trip.outbound.depart == at("09:00")
    assert trip.stays[0].start == at("10:00")
    assert trip.stays[0].wait_minutes < 20


async def test_goes_home_after_the_visit_and_knows_the_last_chance() -> None:
    trip = await plan()
    assert trip.homebound.depart == at("11:30")
    assert trip.last_chance.depart == at("20:00")
    assert not any("last connection" in text for text in trip.warnings)


async def test_few_requests_and_only_for_the_chosen_place() -> None:
    railway = Railway()
    await plan(railway=railway)
    assert len(railway.requests) <= 4


async def test_unconfirmed_places_are_never_planned_but_named() -> None:
    place = town(
        attraction("museum"),
        attraction("tower", opening={"status": "unknown"}),
        attraction("garden", price={"status": "unknown"}),
        attraction("chapel", opening=hours("10:00", "17:00", closed_on=["01-02"])),
        attraction("palace", price={"status": "paid", "adult_cents": 9900}),
    )
    trip = await plan(place)
    assert [stay.attraction.id for stay in trip.stays] == ["museum"]
    assert trip.left_out == (
        "Tower: opening times not confirmed, please check yourself",
        "Garden: price not confirmed, please check yourself",
        "Chapel: closed on this day",
        "Palace: over your budget",
    )


async def test_budget_forces_a_choice() -> None:
    place = town(*(attraction(f"museum{i}") for i in range(4)))
    trip = await plan(place, budget_cents=1300)
    check(trip, budget_cents=1300)
    assert len(trip.stays) == 2
    assert all("does not fit" in text for text in trip.left_out)


@pytest.mark.parametrize(
    ("ticket", "verdict", "state"),
    [
        ("deutschlandticket", "eligible", "covered"),
        ("deutschlandticket", "unknown", "unknown"),
        ("deutschlandticket", "not_eligible", "not_covered"),
        ("none", "eligible", "unknown"),
    ],
)
async def test_fare_is_never_invented(ticket: str, verdict: str, state: str) -> None:
    trip = await plan(railway=Railway(ticket=verdict), ticket=ticket)
    assert trip.costs.transport == state
    assert trip.costs.complete == (state == "covered")


async def test_warnings_for_tight_changes_and_last_connection() -> None:
    railway = Railway(last="11:30", shortest_change_minutes=2)
    trip = await plan(railway=railway)
    check(trip)
    text = " / ".join(trip.warnings)
    assert "only 2 spare minutes" in text
    assert "last connection home" in text
    assert "timetable" in text


async def test_rain_is_mentioned_for_outdoor_plans() -> None:
    trip = await plan(town(attraction("park", indoor=False)), weather=RAIN)
    assert any("Rain is likely" in text for text in trip.warnings)


@pytest.mark.parametrize(
    ("place", "railway", "values", "message"),
    [
        (town(attraction("a", opening={"status": "unknown"})), Railway(), {}, "confirmed as open"),
        (town(), Railway(last="07:00"), {}, "No connection to this place"),
        (town(), Railway(first="20:45"), {}, "No connection home|leave no time|No connection to"),
        (town(), Railway(last="09:30"), {}, "leave no time"),
        (town(), Railway(), {"budget_cents": 100}, "No visit"),
    ],
)
async def test_impossible_trips_say_why(
    place: Destination, railway: Railway, values: dict[str, Any], message: str
) -> None:
    with pytest.raises(NoTrip, match=message):
        await plan(place, railway, **values)


async def test_outbound_before_the_wish_is_not_offered() -> None:
    class Early(Railway):
        async def rides(self, *args: Any, **values: Any) -> list[Any]:
            return [ride(at("07:30")), *await super().rides(*args, **values)]

    trip = await plan(railway=Early())
    assert trip.outbound.depart >= at("08:00")
