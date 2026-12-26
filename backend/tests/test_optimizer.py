from __future__ import annotations

import random
from typing import Any

import pytest
from pydantic import ValidationError

from wander.optimizer import Attraction, Plan, PlanStatus, Problem, brute_force, optimize

ALL_DAY = ((0, 1440),)


def place(name: str, **changes: Any) -> Attraction:
    values: dict[str, Any] = {"score": 100, "visit_minutes": 60, "opening": ALL_DAY}
    return Attraction(id=name, **(values | changes))


def trip(*attractions: Attraction, walk: int = 10, **changes: Any) -> Problem:
    size = len(attractions) + 1
    matrix = tuple(tuple(0 if i == j else walk for j in range(size)) for i in range(size))
    values: dict[str, Any] = {
        "walking": matrix,
        "start": 600,
        "end": 1080,
        "budget_cents": 2500,
        "max_walking": 120,
    }
    return Problem(attractions=attractions, **(values | changes))


def ids(plan: Plan) -> list[str]:
    return [visit.attraction_id for visit in plan.visits]


def violations(problem: Problem, plan: Plan) -> list[str]:
    """Checks a plan from scratch, without using any code from the optimiser."""
    index = {attraction.id: i for i, attraction in enumerate(problem.attractions, start=1)}
    found, now, position, walking, cost = [], problem.start, 0, 0, 0
    for visit in plan.visits:
        spot = index[visit.attraction_id]
        attraction = problem.attractions[spot - 1]
        walking += problem.walking[position][spot]
        if visit.start < now + problem.walking[position][spot]:
            found.append(f"{visit.attraction_id}: starts before arrival")
        if visit.end - visit.start != attraction.visit_minutes:
            found.append(f"{visit.attraction_id}: wrong duration")
        if not any(o <= visit.start and visit.end <= c for o, c in attraction.opening):
            found.append(f"{visit.attraction_id}: closed")
        now, position, cost = visit.end, spot, cost + attraction.cost_cents
    if plan.visits:
        walking += problem.walking[position][0]
        now += problem.walking[position][0]
    if len(set(ids(plan))) != len(plan.visits):
        found.append("visited twice")
    if now > problem.end:
        found.append("misses the return")
    if cost > problem.budget_cents:
        found.append("over budget")
    if walking > problem.max_walking:
        found.append("walks too far")
    if (walking, cost, now) != (plan.walking_minutes, plan.cost_cents, plan.back_at_station):
        found.append("reported totals are wrong")
    return found


def random_problem(seed: int, count: int) -> Problem:
    rng = random.Random(seed)
    attractions = []
    for number in range(count):
        opens = rng.randrange(540, 840, 15)
        opening = [(opens, opens + rng.randrange(60, 300, 15))]
        if rng.random() < 0.3:  # closed for lunch
            again = opening[0][1] + 45
            opening.append((again, again + 120))
        attractions.append(
            place(
                f"p{number}",
                score=rng.randrange(10, 200),
                visit_minutes=rng.randrange(20, 100, 5),
                cost_cents=rng.choice([0, 0, 500, 900, 1400]),
                opening=tuple(opening),
            )
        )
    matrix = tuple(
        tuple(0 if i == j else rng.randrange(3, 35) for j in range(count + 1))
        for i in range(count + 1)
    )
    return Problem(
        attractions=tuple(attractions),
        walking=matrix,
        start=600,
        end=rng.randrange(780, 1140, 15),
        budget_cents=rng.choice([0, 1000, 2500]),
        max_walking=rng.choice([30, 60, 120]),
        walking_penalty=rng.choice([0, 1, 3]),
    )


@pytest.mark.parametrize("seed", range(60))
def test_matches_brute_force_and_breaks_no_rule(seed: int) -> None:
    problem = random_problem(seed, count=2 + seed % 5)
    plan = optimize(problem)
    assert plan.status is PlanStatus.OPTIMAL
    best = brute_force(problem)
    assert (plan.objective, plan.back_at_station) == (best.objective, best.back_at_station)
    assert violations(problem, plan) == []


def test_random_problems_are_not_trivial() -> None:
    """Guards the test above: most instances must force a real choice."""
    problems = [random_problem(seed, count=2 + seed % 5) for seed in range(60)]
    sizes = [(len(optimize(p).visits), len(p.attractions)) for p in problems]
    assert sum(0 < used < available for used, available in sizes) > 30


def test_skips_what_does_not_fit_the_budget() -> None:
    plan = optimize(trip(place("palace", score=500, cost_cents=3000), place("park")))
    assert ids(plan) == ["park"]


def test_orders_visits_by_opening_hours() -> None:
    morning = place("market", opening=((600, 700),))
    evening = place("viewpoint", opening=((900, 1080),))
    assert ids(optimize(trip(evening, morning))) == ["market", "viewpoint"]


def test_visit_must_fit_into_one_opening_period() -> None:
    split = place("chapel", visit_minutes=60, opening=((600, 650), (700, 740)))
    assert ids(optimize(trip(split))) == []


def test_return_deadline_includes_the_way_back() -> None:
    assert ids(optimize(trip(place("museum"), end=680))) == ["museum"]
    assert ids(optimize(trip(place("museum"), end=679))) == []


def test_not_worth_the_walk() -> None:
    dull = trip(place("bench", score=15), walk=10)
    assert ids(optimize(dull)) == []


def test_no_attractions() -> None:
    plan = optimize(trip())
    assert (plan.visits, plan.objective, plan.back_at_station) == ((), 0, 600)


def test_invalid_input_is_rejected() -> None:
    with pytest.raises(ValidationError, match="matrix"):
        trip(place("a"), walking=((0,),))
    with pytest.raises(ValidationError, match="end"):
        trip(end=1)
    with pytest.raises(ValidationError, match="negative"):
        trip(place("a"), walking=((0, -1), (1, 0)))


def test_equally_good_plans_do_not_start_with_waiting() -> None:
    """The park is always open, the museum opens late. Going to the park first saves an hour."""
    park = Attraction(id="park", score=100, visit_minutes=60, opening=((0, 1440),))
    museum = Attraction(id="museum", score=100, visit_minutes=60, opening=((660, 1020),))
    problem = Problem(
        attractions=(museum, park),
        walking=((0, 5, 5), (5, 0, 5), (5, 5, 0)),
        start=540,
        end=1200,
        budget_cents=0,
        max_walking=60,
    )
    plan = optimize(problem)
    assert [visit.attraction_id for visit in plan.visits] == ["park", "museum"]
    assert plan.back_at_station == brute_force(problem).back_at_station == 725
