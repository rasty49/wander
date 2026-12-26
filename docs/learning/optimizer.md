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

## Why CP-SAT

| Option | Assessment |
|---|---|
| Greedy choice | Simple, but can miss much better plans |
| Integer programming | Works, but "only if used" conditions need large constants that weaken it |
| **CP-SAT** | Handles conditions and circuits directly, and can *prove* optimality |
| Local search | Scales further, but gives no proof |

Measured on one laptop, six random instances per size, all proven optimal:

| Places | Median | Slowest |
|---|---|---|
| 8 | 0.05 s | 0.05 s |
| 16 | 0.14 s | 0.27 s |
| 25 | 0.59 s | 1.57 s |

One destination rarely needs more than 25 candidates, so a heuristic is not needed for now.

## How we know it is right

- 60 random problems give the same objective as brute force.
- A checker that shares no code with the optimiser verifies every rule.
- A further test makes sure that most random problems force a real choice. Otherwise the comparison would prove little.

## Limits of the model

- Rewards simply add up. Three similar museums count as three full experiences.
- Walking times are fixed inputs, and local buses are ignored.
- The best plan depends on how scores and the walking penalty are set. "Optimal" means optimal for those numbers.
