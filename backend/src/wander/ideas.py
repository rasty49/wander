"""Ranks destinations for one day. Uses the catalogue and the forecast, never live transport.

VRR allows requests for real users only, so nothing is asked in bulk. Travel times here are
rough guesses. ``planner`` looks up real connections once a traveller has chosen.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Sequence

from pydantic import BaseModel, ConfigDict

from wander.catalogue import Attraction, Destination, Interest, OpenState
from wander.geo import (
    Point,
    StraightLineEstimator,
    TravelEstimator,
    daylight,
    distance_km,
    walking_minutes,
)
from wander.requests import TripRequest
from wander.weather import Weather

MIN_MINUTES_ON_SITE = 90
DAY_START, DAY_END = 6 * 60, 22 * 60
"""Places without closing times are planned only between these hours."""
NEEDS_DAYLIGHT = frozenset({Interest.NATURE, Interest.HIKING, Interest.VIEWS, Interest.WATER})


class Option(BaseModel):
    """An attraction as it is on the chosen day."""

    model_config = ConfigDict(frozen=True)

    attraction: Attraction
    state: OpenState
    periods: tuple[tuple[int, int], ...]
    """When a visit may take place, in minutes after midnight."""
    cost_cents: int | None
    """What this traveller pays. ``None`` means the price is unknown."""
    score: int
    matches: tuple[Interest, ...]

    @property
    def plannable(self) -> bool:
        """Only confirmed facts enter a plan."""
        return self.state is OpenState.OPEN and bool(self.periods) and self.cost_cents is not None


class Idea(BaseModel):
    model_config = ConfigDict(frozen=True)

    destination: Destination
    score: int
    """0 to 100. Only compares ideas for the same request."""
    reasons: tuple[str, ...]
    cautions: tuple[str, ...]
    travel_minutes_estimate: int
    distance_km: int
    weather: Weather
    options: tuple[Option, ...]
    things_to_do: int
    """How many attractions are open, affordable and close enough on this day."""


def suggest(
    destinations: Iterable[Destination],
    request: TripRequest,
    forecasts: Sequence[Weather],
    *,
    estimator: TravelEstimator | None = None,
) -> list[Idea]:
    """All destinations that can work on this day, best first."""
    estimator = estimator or StraightLineEstimator()
    ideas = [
        idea
        for destination, weather in zip(destinations, forecasts, strict=True)
        if (idea := _rate(destination, request, weather, estimator)) is not None
    ]
    return sorted(ideas, key=lambda idea: (-idea.score, idea.travel_minutes_estimate))


def surprise(ideas: Sequence[Idea], *, seed: int, exclude: frozenset[str] = frozenset()) -> Idea:
    """One idea from the better half. Better ones are likelier, but none is certain."""
    remaining = [idea for idea in ideas if idea.destination.id not in exclude]
    if not remaining:
        raise LookupError("no destination left")
    pool = remaining[: max(3, len(remaining) // 2)]
    weights = [max(1, idea.score) ** 2 for idea in pool]
    return random.Random(seed).choices(pool, weights)[0]


def options_on(destination: Destination, request: TripRequest, weather: Weather) -> list[Option]:
    """Opening, price and score of every attraction for this traveller on this day."""
    return [_option(attraction, request, weather) for attraction in destination.attractions]


def _option(attraction: Attraction, request: TripRequest, weather: Weather) -> Option:
    state, periods = attraction.opening_on(request.day)
    if attraction.opening.status == "always" and state is OpenState.OPEN:
        start, end = DAY_START, DAY_END
        if not attraction.indoor and attraction.interests & NEEDS_DAYLIGHT:
            rise, fall = daylight(request.day, (attraction.lat, attraction.lon))
            start, end = rise.hour * 60 + rise.minute, fall.hour * 60 + fall.minute
        periods = ((start, end),)
    late = attraction.opening.last_admission_minutes
    if late > attraction.visit_minutes:
        # Entering after the last admission is impossible, even for a short visit.
        periods = tuple(
            (a, b - (late - attraction.visit_minutes))
            for a, b in periods
            if b - (late - attraction.visit_minutes) > a
        )
    matches = tuple(sorted(attraction.interests & request.interests))
    score = 60 + min(3, len(matches)) * 40 if request.interests else 100
    if weather.wet:
        score += 25 if attraction.indoor else -35
    return Option(
        attraction=attraction,
        state=state,
        periods=periods,
        cost_cents=attraction.cost_on(request.day, student=request.student),
        score=score,
        matches=matches,
    )


def too_far(attraction: Attraction, start: Point, request: TripRequest) -> bool:
    """Whether the walk there and back alone is more than the traveller wants."""
    walk = walking_minutes(start, (attraction.lat, attraction.lon))
    return 2 * walk > request.activity.max_walking


def _rate(
    destination: Destination, request: TripRequest, weather: Weather, estimator: TravelEstimator
) -> Idea | None:
    place = (destination.lat, destination.lon)
    travel = estimator.minutes(request.origin.point, place)
    window = int((request.latest_return - request.earliest_departure).total_seconds() // 60)
    on_site = window - 2 * travel
    if on_site < MIN_MINUTES_ON_SITE:
        return None
    first = request.depart.hour * 60 + request.depart.minute + travel
    last = first + on_site

    options = options_on(destination, request, weather)
    usable = [
        option
        for option in options
        if option.plannable
        and (option.cost_cents or 0) <= request.budget_cents
        and not too_far(option.attraction, place, request)
        and any(
            min(b, last) - max(a, first) >= option.attraction.visit_minutes
            for a, b in option.periods
        )
    ]
    if not usable:
        return None

    wanted = request.interests
    found = {interest for option in usable for interest in option.matches}
    if wanted and not found:
        return None
    fit = len(found) / min(3, len(wanted)) if wanted else 0.7
    content = min(1.0, sum(option.attraction.visit_minutes for option in usable) / 240)
    nearness = 1 - 2 * travel / window
    dry = [option.attraction.indoor for option in usable]
    comfort = sum(dry) / len(dry) if weather.wet else 0.75
    score = 40 * min(1.0, fit) + 25 * content + 20 * nearness + 15 * comfort

    return Idea(
        destination=destination,
        score=round(score),
        reasons=tuple(_reasons(usable, found, request, weather, travel)),
        cautions=tuple(_cautions(options, place, request)),
        travel_minutes_estimate=travel,
        distance_km=round(distance_km(request.origin.point, place)),
        weather=weather,
        options=tuple(options),
        things_to_do=len(usable),
    )


def _reasons(
    usable: list[Option],
    found: set[Interest],
    request: TripRequest,
    weather: Weather,
    travel: int,
) -> Iterable[str]:
    if found:
        yield f"Matches your interest in {_join(sorted(found))}"
    names = [option.attraction.name for option in usable]
    yield f"Open on {request.day:%A}: {_join(names)}"
    free = [option for option in usable if option.cost_cents == 0]
    if len(free) == len(usable):
        yield "Everything planned here is free"
    else:
        total = sum(option.cost_cents or 0 for option in usable)
        fits = "all of it fits" if total <= request.budget_cents else "you can choose within"
        yield f"Admissions add up to {euros(total)}, so {fits} your {euros(request.budget_cents)}"
    if weather.wet and any(option.attraction.indoor for option in usable):
        yield "Rain is likely, and there is something to do indoors"
    dry = weather.available and (weather.rain_probability or 0) < 30 and not weather.wet
    if dry and not all(option.attraction.indoor for option in usable):
        yield "Little rain expected, good for being outside"
    if travel <= 60:
        yield "Close by, so more of the day is left"


def _cautions(options: list[Option], start: Point, request: TripRequest) -> Iterable[str]:
    for option in options:
        name = option.attraction.name
        if option.state is OpenState.CLOSED:
            yield f"{name} is closed on this day"
        elif option.state is OpenState.UNKNOWN:
            yield f"Opening times of {name} are not confirmed for this day"
        elif option.cost_cents is None:
            yield f"The price of {name} is not confirmed"
        elif option.cost_cents > request.budget_cents:
            yield f"{name} costs more than your budget"
        elif too_far(option.attraction, start, request):
            yield f"{name} is a longer walk than you want"


def euros(cents: int) -> str:
    return f"€{cents // 100}" if cents % 100 == 0 else f"€{cents / 100:.2f}"


def _join(parts: Sequence[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
