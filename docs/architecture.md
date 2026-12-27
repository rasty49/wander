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
| `demo.py` | Invented connections and weather. Saved days stay in memory | No |
| `timing.py` | Measures the parts of a request for the `Server-Timing` header | No |
| `store.py` | Save, load, complete and delete a day | Database |
| `api.py` | HTTP, error messages | Connects the parts |

## Decisions

**The catalogue is JSON in Git, not in the database.** It is small, changes rarely, and every change should be reviewable with its source. Trade-off: editing needs a commit.

**A saved day is stored whole, as JSON, until it is over.** It shows what was planned at that time, even if the catalogue changes later. After the day, the connections and the home stop are deleted, and only the place, the visits and the admission costs stay. The timetable data belongs to VRR, and nobody needs to know where a trip began.

**Only trips planned by the server can be saved.** The browser sends the number of a plan, not the plan. Otherwise anyone could publish invented trips under this address. Trade-off: the last 500 plans are kept in memory, so the backend must run as a single process, and a restart forgets plans that were not saved.

**No accounts.** Each saved day has a long random address, and the browser remembers the list. Trade-offs: whoever has the address can open, complete and delete the day, and clearing the browser loses the list.

**Types come from the backend.** `npm run types` turns the OpenAPI description into TypeScript, so a changed field fails the build instead of the page. A test fails if `openapi.json` is out of date and says how to renew it.

**The database is optional.** Without it, everything except saving works.

**No LLM.** Free-text wishes could be translated into the form later. A model would never choose times, connections or prices.

## If something fails

| Failure | Result |
|---|---|
| VRR does not answer | Clear message; ideas still work |
| No weather | Ideas and trips appear, marked as without forecast |
| Map does not load | The itinerary is complete without it |
| Database missing at the start | Saving is hidden, everything else works |
| Database lost later | Clear message on saved days; planning still works |
| Optimiser hits its time limit of 3 seconds | The best plan so far, with a note that a better one may exist |

## Running it for real

```bash
cd frontend && npm ci && npm run build && npm start
cd backend && uv sync --no-dev && uv run --no-dev uvicorn wander.api:create_app --factory --port 8100
```

Set `WANDER_BACKEND_URL` before `npm run build` if the backend has another address: Next.js fixes it at build time. The database tables are created at the first start.

This is enough for a private installation. A public one also needs the registration at VRR, a limit on requests per visitor, a weather source that allows the use, and an imprint and privacy notice under German law.

## Changing TransitCore and Wander together

Wander installs the TransitCore release named in `backend/pyproject.toml`. To try local changes without editing any file, install your copy over it and tell uv not to undo that:

```bash
cd backend
uv sync
uv pip install --editable ../../transitcore
uv run --no-sync pytest
```

`uv sync` brings the release back.
