# How Wander plans a day

```mermaid
flowchart LR
    C[Catalogue<br/>47 places] --> R[Rank ideas]
    W[Open-Meteo<br/>one request] --> R
    R -->|traveller picks one<br/>or opens a surprise| P[Plan trip]
    V[VRR through TransitCore] --> P
    P --> O[Optimiser] --> T[Complete day]
```

## 1. Ideas: offline

VRR allows its timetable service for live questions from users. Asking for connections to 47 places at once would be bulk retrieval. So ideas are ranked from local data:

1. **Exclude** places that cannot work: nothing confirmed as open, over budget, too far to walk, no matching interest, or less than 90 minutes on site.
2. **Score** the rest from 0 to 100:

| Part | Points |
|---|---|
| Interests covered | 40 |
| How much there is to do | 25 |
| Short travel time | 20 |
| Comfort: indoor places if rain is likely | 15 |

**Travel time is a rough guess here:** 22 minutes plus 1.7 minutes per kilometre in a straight line. It was set from a few live connections from Bochum.

*Removed before publication: a comparison with live VRR data.*

The guess only ranks and filters. A place on a fast line can look worse than it is.

## 2. The chosen trip: live

Normally three questions go to VRR, at most eight:

1. A connection there. If everything is still closed on arrival, it first looks for a later one that arrives for the opening.
2. The last connections that are home in time.
3. The connection home after the last visit.

Each question first asks for connections that clearly accept the Deutschlandticket. If there are none, it is repeated without that condition, and Wander shows the honest verdict.

## 3. The day on site

`optimizer.py` picks and orders the visits. It maximises the score of the visited places minus walking, within opening hours, budget, walking limit and the last way home. Among equally good days it takes the one that ends first. See [optimizer.md](optimizer.md).

- **Daylight:** views, nature and water without closing times are planned only between sunrise and sunset.
- **Buffers:** 5 minutes after arriving, 10 minutes before leaving.
- **Walking times** are estimates: straight line times 1.3, at 4.5 km/h. Hills are ignored.

## What is never guessed

| Unknown | What Wander does |
|---|---|
| Opening times | Does not plan the place, lists it as "not confirmed" |
| Public holiday, Christmas Eve or New Year's Eve, source is silent | Treats the day as unknown |
| Facts read more than 270 days before the trip | Treats them as unknown |
| Price | Does not plan the place, lists it |
| Student price | Uses the full price |
| Deutschlandticket | Shows "not known" and does not call the cost a total |
| Fare without the ticket | Says that the fare is missing |
| Weather too far ahead | Says that there is no forecast |

The rules for opening times and prices are in [catalogue.md](catalogue.md).

## Replacing the provider

Two small interfaces separate Wander from VRR: `TransitGateway` (in `transit.py`) searches stops and finds connections, `TravelEstimator` (in `geo.py`) makes the rough guess. Demo mode is a second `TransitGateway`.
