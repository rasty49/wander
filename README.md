# Wander

Plans spontaneous, affordable day trips by public transport, starting in North Rhine-Westphalia.

**Status: early development.** Only the itinerary optimiser exists. There is no web app, no live transport data and no attraction data yet.

## What works

`wander.optimizer` picks and orders the attractions of one day within opening hours, budget, walking limit and return deadline.

```python
from wander.optimizer import Attraction, Problem, optimize

museum = Attraction(id="museum", score=120, visit_minutes=90, cost_cents=900, opening=((600, 1020),))
park = Attraction(id="park", score=80, visit_minutes=60, opening=((0, 1440),))
plan = optimize(Problem(
    attractions=(museum, park),
    walking=((0, 10, 15), (10, 0, 5), (15, 5, 0)),  # minutes; index 0 is the station
    start=600, end=960, budget_cents=2500, max_walking=60,
))
```

## Test

```bash
cd backend
uv sync
uv run pytest
```

How it works: [docs/learning/optimizer.md](docs/learning/optimizer.md). Code: [MIT](LICENSE).
