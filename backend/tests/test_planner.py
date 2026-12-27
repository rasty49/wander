from __future__ import annotations

import asyncio
import time
from datetime import date, timedelta
from typing import Any

import pytest

from tests.fakes import Railway, at, attraction, hours, ride, town, trip_request
from wander.catalogue import Destination, OpenState, load
from wander.optimizer import Plan, PlanStatus, Problem, optimize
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


async def test_keeps_a_buffer_before_the_last_train() -> None:
    """The last train leaves at 11:30, and the museum opens at 10:00."""
    railway = Railway(last="11:30")
    trip = await plan(town(attraction("museum", visit_minutes=70)), railway)
    check(trip)
    assert trip.homebound.depart == at("11:30")
    with pytest.raises(NoTrip):  # It would end a few minutes before the train leaves.
        await plan(town(attraction("museum", visit_minutes=82)), railway)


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
        (town(), Railway(), {"budget_cents": 100}, "budget and walking"),
        (town(attraction("a", opening=hours("06:00", "07:30"))), Railway(), {}, "No visit"),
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


@pytest.mark.parametrize(
    "day",
    [date(2027, 1, 2), date(2027, 1, 16), date(2027, 2, 6), date(2027, 5, 1), date(2027, 7, 14)],
)
async def test_every_real_destination_keeps_its_promises(day: date) -> None:
    """The real catalogue with the invented railway: winter, carnival, a holiday, summer."""
    planned = 0
    for place in load():
        try:
            trip = await plan(place, Railway(day=day), day=day)
        except NoTrip:
            continue
        planned += 1
        check(trip, day=day)
        for stay in trip.stays:
            state, periods = stay.attraction.opening_on(day)
            assert state is OpenState.OPEN
            midnight = stay.start.replace(hour=0, minute=0)
            start, end = (
                (moment - midnight).total_seconds() / 60 for moment in (stay.start, stay.end)
            )
            assert any(opens <= start and end <= closes for opens, closes in periods)
            last = stay.attraction.opening.last_admission_minutes
            assert any(opens <= start <= closes - last for opens, closes in periods)
    assert planned >= 15


async def test_an_unproven_plan_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def cut_short(problem: Problem, **values: Any) -> Plan:
        return optimize(problem, **values).model_copy(update={"status": PlanStatus.FEASIBLE})

    assert not any("ran out of time" in line for line in (await plan()).warnings)
    monkeypatch.setattr("wander.planner.optimize", cut_short)
    trip = await plan()
    assert not trip.proven_best
    assert any("ran out of time" in line for line in trip.warnings)


@pytest.mark.parametrize(("visit", "far"), [(15, True), (240, False)])
async def test_a_day_of_mostly_travelling_is_a_warning_not_a_reason(visit: int, far: bool) -> None:
    trip = await plan(town(attraction("museum", visit_minutes=visit)))
    assert (trip.times.travel_minutes * 2 > trip.times.total_minutes) is far
    assert any("spent travelling" in line for line in trip.warnings) is far
    assert any("spent travelling" in line for line in trip.reasons) is not far


async def test_an_unaffordable_place_does_not_set_the_alarm_clock() -> None:
    """Regression: the plan left at 08:00 for a place that was over the budget."""
    place = town(
        attraction(
            "palace", opening=hours("08:00", "18:00"), price={"status": "paid", "adult_cents": 9900}
        ),
        attraction("museum", opening=hours("14:00", "18:00")),
    )
    trip = await plan(place)
    assert trip.outbound.depart == at("13:00")
    assert "Palace: over your budget" in trip.left_out


async def test_walking_limit_and_penalty() -> None:
    ruin = attraction("ruin", lat=51.515, visit_minutes=30)
    trip = await plan(town(attraction("museum"), ruin), activity="easy")
    assert [stay.attraction.id for stay in trip.stays] == ["museum"]
    assert trip.left_out == ("Ruin: a longer walk than you want",)
    trip = await plan(town(attraction("museum"), ruin), activity="active")
    assert len(trip.stays) == 2
    # Two ways to spend the budget. The nearer one wins, because walking costs score.
    pair = town(attraction("far", lat=51.505), attraction("near", lat=51.501))
    trip = await plan(pair, budget_cents=600)
    assert [stay.attraction.id for stay in trip.stays] == ["near"]


async def test_other_travellers_do_not_wait_for_the_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(problem: Problem, **values: Any) -> Plan:
        time.sleep(0.2)
        return optimize(problem, **values)

    monkeypatch.setattr("wander.planner.optimize", slow)
    ticks = 0

    async def others() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    task = asyncio.create_task(others())
    await plan()
    task.cancel()
    assert ticks >= 5


async def test_a_wet_walk_to_a_dull_place_is_not_worth_it() -> None:
    dull = attraction("meadow", lat=51.51, indoor=False, interests=["nature"], visit_minutes=30)
    place = town(attraction("gallery", interests=["art"]), dull)
    trip = await plan(place, weather=RAIN, interests=["art"], activity="active")
    assert [stay.attraction.id for stay in trip.stays] == ["gallery"]
    trip = await plan(place, interests=["art"], activity="active")
    assert len(trip.stays) == 2
