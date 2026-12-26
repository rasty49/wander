"""Chooses and orders the attractions of one day trip.

This is the orienteering problem with time windows: visit the most rewarding subset of
places, starting and ending at the station, within time, budget and walking limits.

Times are whole minutes from an arbitrary zero, for example midnight. Money is in cents.
Integers keep the exact solver exact.
"""

from __future__ import annotations

from enum import StrEnum
from itertools import permutations
from typing import Self

from ortools.sat.python import cp_model
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class Attraction(_Model):
    id: str
    score: int = Field(ge=0, le=1000)
    """How well the place fits the traveller's interests."""
    visit_minutes: int = Field(ge=1)
    cost_cents: int = Field(default=0, ge=0)
    opening: tuple[tuple[int, int], ...]
    """Opening periods as (open, close). The whole visit must fit into one of them."""


class Problem(_Model):
    attractions: tuple[Attraction, ...]
    walking: tuple[tuple[int, ...], ...]
    """Walking minutes between places. Row and column 0 are the station, i + 1 is
    ``attractions[i]``. The matrix need not be symmetric: hills exist."""
    start: int
    """Arrival at the station."""
    end: int
    """Latest time to be back at the station, including any safety buffer."""
    budget_cents: int = Field(ge=0)
    max_walking: int = Field(ge=0)
    walking_penalty: int = Field(default=1, ge=0)
    """Score lost per minute of walking."""

    @model_validator(mode="after")
    def _check(self) -> Self:
        size = len(self.attractions) + 1
        if len(self.walking) != size or any(len(row) != size for row in self.walking):
            raise ValueError(f"walking must be a {size} x {size} matrix")
        if any(minutes < 0 for row in self.walking for minutes in row):
            raise ValueError("walking times must not be negative")
        if self.end < self.start:
            raise ValueError("end must not be before start")
        return self


class Visit(_Model):
    attraction_id: str
    start: int
    end: int


class PlanStatus(StrEnum):
    OPTIMAL = "optimal"
    """Proven: no better plan exists for this input."""
    FEASIBLE = "feasible"
    """Valid, but the time limit ended the search before a proof."""


class Plan(_Model):
    status: PlanStatus
    visits: tuple[Visit, ...]
    objective: int
    walking_minutes: int
    cost_cents: int
    back_at_station: int


def optimize(problem: Problem, *, time_limit_seconds: float = 5.0) -> Plan:
    """Find the best plan with CP-SAT. Staying at the station is always possible.

    Among equally good plans, the one that is finished first wins. Otherwise a day could
    start with hours of waiting.
    """
    model = cp_model.CpModel()
    places = range(1, len(problem.attractions) + 1)
    visited = {i: model.new_bool_var(f"visited_{i}") for i in places}
    begins = {i: model.new_int_var(problem.start, problem.end, f"begin_{i}") for i in places}

    # The circuit visits each chosen place once. A self-loop marks a skipped place.
    arcs: list[tuple[int, int, cp_model.IntVar]] = []
    for i in range(len(places) + 1):
        for j in range(len(places) + 1):
            if i != j:
                arcs.append((i, j, model.new_bool_var(f"walk_{i}_{j}")))
    stay = model.new_bool_var("stay_at_station")
    model.add_circuit(
        [(i, j, var) for i, j, var in arcs]
        + [(i, i, visited[i].negated()) for i in places]
        + [(0, 0, stay)]
    )

    home = model.new_int_var(problem.start, problem.end, "home")
    for i, j, used in arcs:
        ready = problem.start if i == 0 else begins[i] + problem.attractions[i - 1].visit_minutes
        arrival = ready + problem.walking[i][j]
        limit = home if j == 0 else begins[j]
        model.add(arrival <= limit).only_enforce_if(used)

    for i in places:
        attraction = problem.attractions[i - 1]
        chosen_periods = []
        for number, (opens, closes) in enumerate(attraction.opening):
            chosen = model.new_bool_var(f"period_{i}_{number}")
            model.add(begins[i] >= opens).only_enforce_if(chosen)
            model.add(begins[i] + attraction.visit_minutes <= closes).only_enforce_if(chosen)
            chosen_periods.append(chosen)
        model.add(sum(chosen_periods) == visited[i])

    walking = sum(problem.walking[i][j] * used for i, j, used in arcs)
    cost = sum(problem.attractions[i - 1].cost_cents * visited[i] for i in places)
    model.add(walking <= problem.max_walking)
    model.add(cost <= problem.budget_cents)
    reward = sum(problem.attractions[i - 1].score * visited[i] for i in places)
    # One point of the main goal outweighs any possible difference in the finishing time.
    weight = problem.end - problem.start + 1
    model.maximize(weight * (reward - problem.walking_penalty * walking) - home)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_workers = 4
    solver.parameters.random_seed = 0
    outcome = solver.solve(model)
    if outcome not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Doing nothing is valid, so this only happens if time ran out immediately.
        return _schedule(problem, (), PlanStatus.FEASIBLE)

    following = {i: j for i, j, used in arcs if solver.value(used)}
    order: list[int] = []
    current = following.get(0, 0)
    while current != 0:
        order.append(current)
        current = following[current]
    status = PlanStatus.OPTIMAL if outcome == cp_model.OPTIMAL else PlanStatus.FEASIBLE
    return _schedule(problem, tuple(order), status)


def brute_force(problem: Problem) -> Plan:
    """Try every order of every subset. A referee for ``optimize`` on tiny inputs: O(n · n!)."""
    best = _schedule(problem, (), PlanStatus.OPTIMAL)
    places = range(1, len(problem.attractions) + 1)
    for size in places:
        for order in permutations(places, size):
            try:
                plan = _schedule(problem, order, PlanStatus.OPTIMAL)
            except ValueError:
                continue
            if (plan.objective, -plan.back_at_station) > (best.objective, -best.back_at_station):
                best = plan
    return best


def _schedule(problem: Problem, order: tuple[int, ...], status: PlanStatus) -> Plan:
    """Visit places in the given order, each as early as possible.

    For a fixed order this loses nothing: starting earlier never makes a later visit
    impossible, and the objective does not depend on the clock.
    """
    now, position, walking, cost, score = problem.start, 0, 0, 0, 0
    visits: list[Visit] = []
    for place in order:
        attraction = problem.attractions[place - 1]
        step = problem.walking[position][place]
        begin = _earliest_start(attraction, now + step)
        now = begin + attraction.visit_minutes
        visits.append(Visit(attraction_id=attraction.id, start=begin, end=now))
        walking += step
        cost += attraction.cost_cents
        score += attraction.score
        position = place
    if order:
        walking += problem.walking[position][0]
        now += problem.walking[position][0]
    if now > problem.end or walking > problem.max_walking or cost > problem.budget_cents:
        raise ValueError("order violates a limit")
    return Plan(
        status=status,
        visits=tuple(visits),
        objective=score - problem.walking_penalty * walking,
        walking_minutes=walking,
        cost_cents=cost,
        back_at_station=now,
    )


def _earliest_start(attraction: Attraction, arrival: int) -> int:
    starts = [
        max(arrival, opens)
        for opens, closes in attraction.opening
        if max(arrival, opens) + attraction.visit_minutes <= closes
    ]
    if not starts:
        raise ValueError(f"{attraction.id} is closed")
    return min(starts)
