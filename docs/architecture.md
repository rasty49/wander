# Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[Next.js app<br/>form, ideas, ticket, trip, map]
    end
    subgraph Backend[FastAPI backend]
        API[api.py] --> I[ideas.py<br/>rank locally]
        API --> P[planner.py<br/>plan one trip]
        P --> O[optimizer.py]
        API --> S[store.py]
        I --> C[catalogue.py]
        P --> T[transit.py]
        I --> W[weather.py]
    end
    UI -->|/api| API
    T --> TC[TransitCore] --> VRR
    W --> OM[Open-Meteo]
    S --> DB[(PostgreSQL)]
    UI --> OFM[OpenFreeMap tiles]
```

## Modules

| Module | Job | Knows about the network? |
|---|---|---|
| `catalogue.py` | Destinations, opening rules, public holidays, checks | No |
| `requests.py` | What the traveller wants | No |
| `ideas.py` | Filter, score and explain places; pick a surprise | No |
| `optimizer.py` | Choose and order visits exactly | No |
| `planner.py` | Combine connections, visits, costs and warnings into one day | Only through `TransitGateway` |
| `transit.py` | Turn TransitCore journeys into the rides Wander shows | Yes |
| `weather.py` | One forecast request for all places, kept for an hour | Yes |
| `store.py` | Save, load and complete a day | Database |
| `api.py` | HTTP, error messages | Connects the parts |

## Decisions

**The catalogue is JSON in Git, not in the database.** It is small, changes rarely, and every change should be reviewable with its source. Trade-off: editing needs a commit.

**A saved day is stored whole, as JSON.** It shows what was planned at that time, even if the catalogue changes later. Trade-off: searching inside saved days is harder. The place and the date have their own columns.

**No accounts.** Each saved day has a long random address, and the browser remembers the list. Trade-offs: whoever has the address can open the day and mark it as done, and clearing the browser loses the list.

**Types come from the backend.** `npm run types` turns the OpenAPI description into TypeScript, so a changed field fails the build instead of the page. The file `openapi.json` must be exported again after a change.

**The database is optional.** Without it, everything except saving works.

**No LLM.** Free-text wishes could be translated into the form later. A model would never choose times, connections or prices.

## If something fails

| Failure | Result |
|---|---|
| VRR does not answer | Clear message; ideas still work |
| No weather | Ideas and trips appear, marked as without forecast |
| Map does not load | The itinerary is complete without it |
| Database missing | Saving is hidden |
| Optimiser hits its time limit of 3 seconds | The best plan so far, with a note that a better one may exist |
