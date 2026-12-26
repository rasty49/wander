# The itinerary optimiser

## The problem

Choose which places to visit, and in which order, to collect the most reward before the train home. This is the **orienteering problem with time windows**. It differs from the travelling salesperson problem, where every place must be visited.

It is NP-hard. Trying every order of every subset costs O(n · n!): fine for 6 places, hopeless for 15.

## The model

- `visited[i]`: is place *i* chosen?
- `walk[i, j]`: do we go directly from *i* to *j*?
- `begin[i]`: when does the visit start?

A circuit constraint forces the chosen walks to form one loop through the station. Skipped places get a loop to themselves. Time constraints apply only to walks that are used.

We maximise *reward − penalty × walking minutes* under limits for opening hours, budget, walking and return.

**Ties:** many schedules collect the same reward, and some of them start with hours of waiting. So among equally good plans, the one that finishes first wins. Both goals fit into one number: the main goal is multiplied by more than the longest possible day, so an earlier finish can never outweigh a better visit.

## Why CP-SAT

| Option | Assessment |
|---|---|
| Greedy choice | Simple, but can miss much better plans |
| Integer programming | Works, but "only if used" conditions need large constants that weaken it |
| **CP-SAT** | Handles conditions and circuits directly, and can *prove* optimality |
| Local search | Scales further, but gives no proof |

![The same invented day planned greedily and exactly](images/optimizer.svg)

Measured on one laptop, 20 random instances per size, all proven optimal:

| Places | CP-SAT, median | CP-SAT, slowest | Trying every order, median of 3 |
|---|---|---|---|
| 4 | 17 ms | 35 ms | 0.3 ms |
| 6 | 22 ms | 0.25 s | 27 ms |
| 8 | 32 ms | 54 ms | 1.1 s |
| 16 | 85 ms | 0.20 s | too slow |
| 25 | 0.17 s | 3.3 s | too slow |

The app stops after 3 seconds and then shows the best plan so far, with a note. With 25 places, that would have happened in 1 of 20 cases.

**Against the greedy method:** best place first, each inserted where it fits best. In 84 random problems with 8 places it missed the best plan in 29 cases. It reached 87 % of the best score on average, and in the worst case nothing.

**Is this too much for the task?** Today, yes: no destination in the catalogue has more than 4 places, and there trying every order is about 50 times faster. CP-SAT pays off once a day can combine places from a whole city.

Repeat the measurements with `uv run python ../tools/benchmark.py`, and draw the figures with `../tools/figures.py`. The raw numbers are in [benchmark.json](benchmark.json).

## How we know it is right

- 60 random problems give the same objective and the same finishing time as brute force.
- A checker that shares no code with the optimiser verifies every rule.
- A further test makes sure that most random problems force a real choice. Otherwise the comparison would prove little.

## Limits of the model

- Rewards simply add up. Three similar museums count as three full experiences.
- Walking times are fixed inputs, and local buses are ignored.
- The best plan depends on how scores and the walking penalty are set. "Optimal" means optimal for those numbers.
