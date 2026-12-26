"""Turns one chosen destination into a complete day: there, on site, and home again.

1. Look up a connection there that fits the first opening time.
2. Look up the last connections that still get home in time.
3. Optimise the visits between the two.
4. Look up the connection home that fits the end of the visits.

That is at most four questions to the transport provider, and only for a trip a user has
chosen. A question is asked twice if no connection clearly accepts the Deutschlandticket.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict

from wander.catalogue import Attraction, Destination
from wander.geo import BERLIN, Point, StraightLineEstimator, TravelEstimator, walking_minutes
from wander.ideas import Option, euros, options_on, too_far
from wander.optimizer import Attraction as Place
from wander.optimizer import PlanStatus, Problem, optimize
from wander.requests import Ticket, TripRequest
from wander.timing import span
from wander.transit import Ride, TransitGateway
from wander.weather import Weather

ARRIVAL_BUFFER = 5
"""Minutes to find the way after arriving."""
RETURN_BUFFER = 10
"""Minutes to spare before the walk to the stop begins."""
TIGHT_CHANGE = 4
"""A change with fewer spare minutes gets a warning."""
MAX_TRAVEL_SHARE = 50
"""Per cent. A day with more travelling than this comes with a warning."""
WALKING_PENALTY = 1
"""Score lost per minute on foot."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class NoTrip(Exception):
    """No complete trip exists. The message is written for the traveller."""


class Stay(_Model):
    """One visit in the plan."""

    attraction: Attraction
    walk_minutes: int
    """Estimated walk from the previous place."""
    start: datetime
    end: datetime
    wait_minutes: int
    """Free time before the visit starts."""
    cost_cents: int
    why: str


class Costs(_Model):
    transport: Literal["covered", "unknown", "not_covered"]
    transport_note: str
    admissions_cents: int
    budget_cents: int
    left_cents: int
    """Budget minus admissions. Fares are only included if they are known to be zero."""
    complete: bool
    """True if nothing is missing from the sum."""


class Times(_Model):
    travel_minutes: int
    visiting_minutes: int
    walking_minutes: int
    free_minutes: int
    total_minutes: int


class Trip(_Model):
    destination: Destination
    outbound: Ride
    stays: tuple[Stay, ...]
    walk_back_minutes: int
    homebound: Ride
    last_chance: Ride
    """The latest connection found that is still home in time."""
    costs: Costs
    times: Times
    weather: Weather
    reasons: tuple[str, ...]
    warnings: tuple[str, ...]
    left_out: tuple[str, ...]
    """Attractions that are not in the plan, each with the reason."""
    proven_best: bool
    """True if the solver proved that no better selection exists under our scores."""


async def plan_trip(
    destination: Destination,
    request: TripRequest,
    weather: Weather,
    gateway: TransitGateway,
    *,
    estimator: TravelEstimator | None = None,
) -> Trip:
    estimator = estimator or StraightLineEstimator()
    anchor: Point = (destination.lat, destination.lon)
    options = options_on(destination, request, weather)
    confirmed = [option for option in options if option.plannable]
    if not confirmed:
        raise NoTrip(f"Nothing at {destination.name} is confirmed as open that day.")
    # What cannot be visited anyway must not decide when the train leaves.
    ready = [
        option
        for option in confirmed
        if (option.cost_cents or 0) <= request.budget_cents
        and not too_far(option.attraction, anchor, request)
    ]
    if not ready:
        raise NoTrip(f"Nothing at {destination.name} fits your budget and walking distance.")

    outbound = await _outbound(request, anchor, ready, gateway, estimator)
    last_chance = await _last_ride_home(request, anchor, gateway)
    arrival = outbound.arrive + timedelta(minutes=ARRIVAL_BUFFER)
    leave = last_chance.depart - timedelta(minutes=RETURN_BUFFER)
    if leave <= arrival:
        raise NoTrip(f"The connections leave no time to see {destination.name}.")

    points = [anchor, *((o.attraction.lat, o.attraction.lon) for o in ready)]
    problem = Problem(
        attractions=tuple(
            Place(
                id=option.attraction.id,
                score=option.score,
                visit_minutes=option.attraction.visit_minutes,
                cost_cents=option.cost_cents or 0,
                opening=option.periods,
            )
            for option in ready
        ),
        walking=tuple(tuple(walking_minutes(a, b) for b in points) for a in points),
        start=_minute(arrival, request),
        end=_minute(leave, request),
        budget_cents=request.budget_cents,
        max_walking=request.activity.max_walking,
        walking_penalty=WALKING_PENALTY,
    )
    # In a thread, so that other travellers do not wait for this plan.
    with span("solver"):
        plan = await asyncio.to_thread(optimize, problem, time_limit_seconds=3)
    if not plan.visits:
        raise NoTrip(f"No visit at {destination.name} fits opening times, budget and connections.")

    by_id = {option.attraction.id: option for option in ready}
    index = {option.attraction.id: number for number, option in enumerate(ready, start=1)}
    stays: list[Stay] = []
    position, free_from = 0, problem.start
    for visit in plan.visits:
        option = by_id[visit.attraction_id]
        walk = problem.walking[position][index[visit.attraction_id]]
        stays.append(
            Stay(
                attraction=option.attraction,
                walk_minutes=walk,
                start=_clock(visit.start, request),
                end=_clock(visit.end, request),
                wait_minutes=visit.start - free_from - walk,
                cost_cents=option.cost_cents or 0,
                why=_why(option, weather),
            )
        )
        position, free_from = index[visit.attraction_id], visit.end
    walk_back = problem.walking[position][0]
    homebound = await _ride_home(
        request, anchor, _clock(plan.back_at_station, request), last_chance, gateway
    )

    proven = plan.status is PlanStatus.OPTIMAL
    warnings = _warnings(request, outbound, homebound, last_chance, weather, stays)
    if not proven:
        warnings.append("Planning ran out of time, so an even better day may exist")

    costs = _costs(request, (outbound, homebound), plan.cost_cents)
    times = _times(outbound, homebound, stays, walk_back)
    if (share := _travel_share(times)) > MAX_TRAVEL_SHARE:
        warnings.insert(0, f"A long way for one day: {share} % of it is spent travelling")
    planned = {stay.attraction.id for stay in stays}
    return Trip(
        destination=destination,
        outbound=outbound,
        stays=tuple(stays),
        walk_back_minutes=walk_back,
        homebound=homebound,
        last_chance=last_chance,
        costs=costs,
        times=times,
        weather=weather,
        reasons=tuple(_trip_reasons(request, stays, costs, times, homebound)),
        warnings=tuple(warnings),
        left_out=tuple(
            _left_out(o, anchor, request) for o in options if o.attraction.id not in planned
        ),
        proven_best=proven,
    )


async def _outbound(
    request: TripRequest,
    anchor: Point,
    ready: list[Option],
    gateway: TransitGateway,
    estimator: TravelEstimator,
) -> Ride:
    """The first good connection, or a later one if everything would still be closed."""
    earliest = request.earliest_departure
    local = request.ticket is Ticket.DEUTSCHLANDTICKET
    opens = _clock(min(start for option in ready for start, _ in option.periods), request)
    guess = earliest + timedelta(minutes=estimator.minutes(request.origin.point, anchor))
    if opens - guess > timedelta(minutes=30):
        later = await gateway.rides(
            request.origin, anchor, when=opens, arrive_by=True, local_only=local
        )
        fitting = [ride for ride in later if ride.depart >= earliest and ride.arrive <= opens]
        if fitting:
            return max(fitting, key=lambda ride: ride.depart)
    rides = await gateway.rides(request.origin, anchor, when=earliest, local_only=local)
    rides = [ride for ride in rides if ride.depart >= earliest]
    if not rides:
        raise NoTrip("No connection to this place was found for your departure time.")
    return min(rides, key=lambda ride: (ride.arrive, -ride.depart.timestamp()))


async def _last_ride_home(request: TripRequest, anchor: Point, gateway: TransitGateway) -> Ride:
    local = request.ticket is Ticket.DEUTSCHLANDTICKET
    rides = await gateway.rides(
        anchor, request.origin, when=request.latest_return, arrive_by=True, local_only=local
    )
    rides = [ride for ride in rides if ride.arrive <= request.latest_return]
    if not rides:
        raise NoTrip(f"No connection home before {request.return_by:%H:%M} was found.")
    return max(rides, key=lambda ride: ride.depart)


async def _ride_home(
    request: TripRequest, anchor: Point, free: datetime, last: Ride, gateway: TransitGateway
) -> Ride:
    """The connection that is home first after the last visit. Never later than ``last``."""
    local = request.ticket is Ticket.DEUTSCHLANDTICKET
    start = free + timedelta(minutes=RETURN_BUFFER)
    rides = await gateway.rides(anchor, request.origin, when=start, local_only=local)
    fitting = [r for r in rides if r.depart >= start and r.arrive <= request.latest_return]
    return min([*fitting, last], key=lambda ride: (ride.arrive, -ride.depart.timestamp()))


def _costs(request: TripRequest, rides: tuple[Ride, Ride], admissions: int) -> Costs:
    state: Literal["covered", "unknown", "not_covered"]
    if request.ticket is Ticket.NONE:
        state, note = "unknown", "Wander has no source for fares. Check the price before you go."
    elif all(ride.ticket == "eligible" for ride in rides):
        state, note = "covered", "The Deutschlandticket covers every ride. No extra fare."
    elif any(ride.ticket == "not_eligible" for ride in rides):
        state, note = "not_covered", "At least one ride needs a separate ticket."
    else:
        state, note = "unknown", "We could not confirm the Deutschlandticket for every ride."
    return Costs(
        transport=state,
        transport_note=note,
        admissions_cents=admissions,
        budget_cents=request.budget_cents,
        left_cents=request.budget_cents - admissions,
        complete=state == "covered",
    )


def _times(outbound: Ride, homebound: Ride, stays: list[Stay], walk_back: int) -> Times:
    total = round((homebound.arrive - outbound.depart).total_seconds() / 60)
    travel = outbound.minutes + homebound.minutes
    visiting = sum(stay.attraction.visit_minutes for stay in stays)
    walking = sum(stay.walk_minutes for stay in stays) + walk_back
    return Times(
        travel_minutes=travel,
        visiting_minutes=visiting,
        walking_minutes=walking,
        free_minutes=total - travel - visiting - walking,
        total_minutes=total,
    )


def _why(option: Option, weather: Weather) -> str:
    parts = []
    if option.matches:
        parts.append(f"fits your interest in {' and '.join(option.matches[:2])}")
    if option.cost_cents == 0:
        parts.append("free")
    if weather.wet and option.attraction.indoor:
        parts.append("dry on a rainy day")
    if not parts:
        parts.append("open and within reach")
    text = ", ".join(parts)
    return text[0].upper() + text[1:]


def _travel_share(times: Times) -> int:
    """Per cent of the day spent on the way there and back."""
    return round(100 * times.travel_minutes / times.total_minutes)


def _trip_reasons(
    request: TripRequest, stays: list[Stay], costs: Costs, times: Times, homebound: Ride
) -> list[str]:
    share = _travel_share(times)
    spare = round((request.latest_return - homebound.arrive).total_seconds() / 60)
    margin = f"{spare // 60} h {spare % 60} min" if spare >= 60 else f"{spare} min"
    reasons = [
        f"{len(stays)} {'stop' if len(stays) == 1 else 'stops'}, all open when you get there",
        f"{euros(costs.admissions_cents)} for admissions, "
        f"{euros(costs.left_cents)} of your budget left",
        f"Home at {homebound.arrive:%H:%M}, {margin} before your limit",
    ]
    found = sorted({i for stay in stays for i in stay.attraction.interests & request.interests})
    if share <= MAX_TRAVEL_SHARE:
        reasons.insert(2, f"{share} % of the day is spent travelling")
    if found:
        reasons.insert(0, f"Covers {', '.join(found)} from your interests")
    return reasons


def _warnings(
    request: TripRequest,
    outbound: Ride,
    homebound: Ride,
    last: Ride,
    weather: Weather,
    stays: list[Stay],
) -> list[str]:
    found = []
    for name, ride in (("way there", outbound), ("way home", homebound)):
        change = ride.shortest_change_minutes
        if change is not None and change < TIGHT_CHANGE:
            found.append(f"On the {name}, one change leaves only {max(change, 0)} spare minutes")
        found.extend(f"{leg.line}: {notice}" for leg in ride.legs for notice in leg.notices)
    if not any(leg.live for ride in (outbound, homebound) for leg in ride.legs):
        found.append("Times are from the timetable. Check for delays on the day")
    if homebound.legs == last.legs:
        found.append("This is the last connection home before your limit")
    if weather.wet and any(not stay.attraction.indoor for stay in stays):
        found.append("Rain is likely, and part of the plan is outdoors")
    if not weather.available:
        found.append("There is no weather forecast for this day yet")
    notes = [
        f"{stay.attraction.name}: {note}"
        for stay in stays
        for note in (stay.attraction.opening.note, stay.attraction.price.note)
        if note
    ]
    return list(dict.fromkeys(found + notes))


def _left_out(option: Option, start: Point, request: TripRequest) -> str:
    name = option.attraction.name
    if option.state.value == "closed":
        return f"{name}: closed on this day"
    if option.state.value == "unknown":
        return f"{name}: opening times not confirmed, please check yourself"
    if option.cost_cents is None:
        return f"{name}: price not confirmed, please check yourself"
    if option.cost_cents > request.budget_cents:
        return f"{name}: over your budget"
    if too_far(option.attraction, start, request):
        return f"{name}: a longer walk than you want"
    return f"{name}: does not fit with the rest of the day"


def _minute(moment: datetime, request: TripRequest) -> int:
    """Minutes after midnight of the travel day."""
    midnight = request.earliest_departure.replace(hour=0, minute=0)
    return round((moment - midnight).total_seconds() / 60)


def _clock(minute: int, request: TripRequest) -> datetime:
    midnight = request.earliest_departure.replace(hour=0, minute=0)
    return (midnight + timedelta(minutes=minute)).astimezone(BERLIN)
