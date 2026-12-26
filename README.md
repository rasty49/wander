# Wander

**One free day. Where will the train take you?**

Wander plans complete day trips by public transport in North Rhine-Westphalia: the way there, what to see, and the way home, within your time and budget.

*Removed before publication: screenshots with live VRR data.*

## An example

*A student in Bochum has a Deutschlandticket, €25 and a free Saturday from 08:00 to 21:00.*

*Removed before publication: a planned day with live VRR data.*

## What it does

- **47 real destinations** with 120 attractions: castles, old towns, museums, industrial giants, trails, lakes and odd places. Opening times and prices link to their source and carry a date.
- **Real connections** from VRR through [TransitCore](../transitcore), including the last way home.
- **The best selection and order of visits**, found by an exact optimiser.
- **Deutschlandticket check** for every ride, with an honest "not known".
- **Weather**, daylight and student prices are taken into account.
- **Surprise mode:** a sealed ticket with true hints. Tear it open.
- **Saved days** in PostgreSQL, if you start the database. No account needed.

**Nothing is made up.** If an opening time, price or ticket rule is not confirmed, Wander says so and leaves the place out of the plan.

## Run it

Requires [uv](https://docs.astral.sh/uv/), Node.js 22 and TransitCore in the folder next to this one.

```bash
cd backend
uv sync
uv run uvicorn wander.api:create_app --factory --port 8100
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3100>. No key and no account are needed.

To save days, copy `.env.example` to `.env`, fill in the two database lines and run `docker compose up -d` before starting the backend.

The example above also runs in the terminal:

```bash
cd backend
uv run python ../examples/bochum_saturday.py
```

## Test

```bash
cd backend && uv run pytest
cd frontend && npm test && npm run typecheck && npm run lint
```

The tests use an invented town and an invented railway. They never call real services.

## How it works

| Document | Content |
|---|---|
| [Architecture](docs/architecture.md) | Modules, decisions, failures |
| [Planning](docs/planning.md) | From wishes to a complete day, and what is never guessed |
| [Optimiser](docs/learning/optimizer.md) | The mathematics |
| [Data you can trust](docs/learning/data.md) | Why "unknown" is a value |
| [Catalogue guide](docs/catalogue_guide.md) | Add or correct a destination |

| Part | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, OR-Tools CP-SAT |
| Frontend | Next.js, TypeScript, MapLibre |
| Data | JSON catalogue in Git, PostgreSQL for saved days |

## Limitations

- **For personal use only so far.** VRR asks for a registration before an app is offered to the public.
- **One destination per day.** Short trips can end early in the afternoon, and distant places can mean more travelling than visiting. Wander warns about that.
- **Opening times age.** They were checked in December 2026, mainly for the winter. Follow the source links before you go.
- **Walking times are estimates**, and rides are drawn straight from stop to stop.
- **Fares are unknown** without a Deutschlandticket.
- **Deutschlandticket exceptions** come from press reports and still need checking against the official list.
- **No live updates** after planning. Check your connection on the day.

## Data and licence

Code: [MIT](LICENSE).

| Data | Source and terms |
|---|---|
| Connections | [VRR](https://www.vrr.de), without guarantee |
| Weather | [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use |
| Map | [OpenFreeMap](https://openfreemap.org), [OpenMapTiles](https://openmaptiles.org), data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL |
| Opening times and prices | Official pages, linked for each place |

The illustrations are drawn in code.
