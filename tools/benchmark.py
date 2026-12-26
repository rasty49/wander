"""How long does the optimiser need? Random problems, the same ones as in the tests.

Run from ``backend``:  uv run python ../examples/benchmark_optimizer.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from tests.test_optimizer import random_problem
from wander.catalogue import load
from wander.optimizer import PlanStatus, optimize

for count in (4, 8, 16, 25):
    seconds, proven = [], 0
    for seed in range(6):
        problem = random_problem(seed, count)
        start = perf_counter()
        plan = optimize(problem, time_limit_seconds=8)
        seconds.append(perf_counter() - start)
        proven += plan.status is PlanStatus.OPTIMAL
    print(
        f"{count:2} places: median {median(seconds):.2f} s, slowest {max(seconds):.2f} s, "
        f"{proven} of 6 proven optimal"
    )
print("Most places at one destination:", max(len(place.attractions) for place in load()))
