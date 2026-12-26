"""Measures the optimiser alone, and complete requests over HTTP. Takes about a minute.

Run from ``backend``:  uv run python ../tools/benchmark.py

The optimiser gets random problems, the same kind as in the tests. The requests go to a real
server in demo mode, where every question to the timetable takes a fixed, pretended time. So
no provider is loaded, and the result does not depend on how fast it happens to be.
"""

from __future__ import annotations

import asyncio
import json
import os
import platform
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from statistics import median, quantiles
from typing import Any

import httpx

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from tests.test_optimizer import random_problem  # noqa: E402
from wander.catalogue import load  # noqa: E402
from wander.optimizer import Plan, PlanStatus, Problem, _schedule, brute_force, optimize  # noqa: E402

PORT = 8190
PRETENDED_DELAY = 0.5
RESULT = ROOT / "docs" / "benchmark.json"


def greedy(problem: Problem) -> Plan:
    """The obvious alternative: best place first, each inserted where it fits best."""
    plan, order = _schedule(problem, (), PlanStatus.FEASIBLE), ()
    places = range(1, len(problem.attractions) + 1)
    for place in sorted(places, key=lambda place: -problem.attractions[place - 1].score):
        for position in range(len(order) + 1):
            candidate = (*order[:position], place, *order[position:])
            try:
                longer = _schedule(problem, candidate, PlanStatus.FEASIBLE)
            except ValueError:
                continue
            if longer.objective > plan.objective:
                plan, best = longer, candidate
        if len(plan.visits) > len(order):
            order = best
    return plan


def seconds(task: Any, problem: Problem) -> float:
    start = time.perf_counter()
    task(problem)
    return time.perf_counter() - start


def optimiser() -> dict[str, Any]:
    sizes = []
    for count in (4, 6, 8, 16, 25):
        problems = [random_problem(seed, count) for seed in range(20)]
        times, proven = [], 0
        for problem in problems:
            start = time.perf_counter()
            proven += optimize(problem, time_limit_seconds=8).status is PlanStatus.OPTIMAL
            times.append(time.perf_counter() - start)
        row = {"places": count, "median_s": median(times), "slowest_s": max(times)}
        row |= {"proven": proven, "problems": len(problems)}
        if count <= 8:
            row["brute_force_median_s"] = median(seconds(brute_force, p) for p in problems[:3])
        sizes.append(row)
        print(row)
    shares = []
    for seed in range(100):
        problem = random_problem(seed, 8)
        best = optimize(problem).objective
        if best > 0:
            shares.append(greedy(problem).objective / best)
    against = {
        "problems": len(shares),
        "greedy_misses_best": sum(share < 1 for share in shares),
        "greedy_mean_share": sum(shares) / len(shares),
        "greedy_worst_share": min(shares),
    }
    print(against)
    return {"sizes": sizes, "greedy": against}


async def requests(delay: float) -> list[dict[str, Any]]:
    server = subprocess.Popen(
        [
            *(sys.executable, "-m", "uvicorn", "wander.api:create_app", "--factory"),
            *("--port", str(PORT), "--log-level", "warning"),
        ],
        env=os.environ
        | {"WANDER_DEMO": "true", "WANDER_DEMO_DELAY_SECONDS": str(delay)}
        | {"WANDER_DATABASE_URL": ""},
    )
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{PORT}", timeout=60) as web:
            for _ in range(100):
                try:
                    assert (await web.get("/api/health")).json()["demo"] is True
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.2)
            # Ideas never ask the timetable, so the delay cannot change them.
            return [
                await load_test(web, path, travellers, delay)
                for path in (("trips",) if delay else ("ideas", "trips"))
                for travellers in (1, 10)
            ]
    finally:
        server.terminate()
        server.wait()


async def load_test(
    web: httpx.AsyncClient, path: str, travellers: int, delay: float
) -> dict[str, Any]:
    origin = (await web.get("/api/stops", params={"q": "Bochum"})).json()[0]
    day = date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)
    wish = {
        "origin": origin, "day": day.isoformat(), "depart": "08:00", "return_by": "21:00",
        "budget_cents": 2500, "student": True,
    }  # fmt: skip
    ideas = (await web.post("/api/ideas", json=wish)).json()["ideas"][:8]
    samples: list[dict[str, float]] = []

    async def traveller(number: int, trips: int) -> None:
        for turn in range(trips):
            place = ideas[(number + turn) % len(ideas)]["destination"]["id"]
            body = wish if path == "ideas" else {"request": wish, "destination_id": place}
            start = time.perf_counter()
            reply = await web.post(f"/api/{path}", json=body)
            total = 1000 * (time.perf_counter() - start)
            assert reply.status_code == 200, reply.text
            parts = dict(p.split(";dur=") for p in reply.headers["Server-Timing"].split(", "))
            samples.append({"client": total} | {k: float(v) for k, v in parts.items()})

    await asyncio.gather(
        *(traveller(n, (10 if delay else 24) // travellers + 1) for n in range(travellers))
    )
    whole = [sample["client"] for sample in samples]
    row = {
        "request": path, "travellers": travellers, "pretended_delay_ms": 1000 * delay,
        "requests": len(samples), "median_ms": median(whole),
        "p95_ms": quantiles(whole, n=20)[-1],
        "median_waiting_for_timetable_ms": median(s.get("transit", 0) for s in samples),
        "median_optimiser_ms": median(s.get("solver", 0) for s in samples),
    }  # fmt: skip
    print(row)
    return row


def rounded(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [rounded(item) for item in value]
    return float(f"{value:.3g}") if isinstance(value, float) else value


if __name__ == "__main__":
    result = {
        "measured": date.today().isoformat(),
        "machine": f"{platform.system()} laptop, {os.cpu_count()} logical processors, "
        f"Python {platform.python_version()}",
        "most_places_at_one_destination": max(len(place.attractions) for place in load()),
        "optimiser": optimiser(),
        "requests": [*asyncio.run(requests(0)), *asyncio.run(requests(PRETENDED_DELAY))],
    }
    text = json.dumps(rounded(result), indent=2) + "\n"
    RESULT.write_text(text, encoding="utf-8", newline="\n")
