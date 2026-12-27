# Wander

**Turn a free Saturday and a Deutschlandticket into an adventure.**

Tell Wander where you start, how much you want to spend and what you like. It finds a place in North Rhine-Westphalia, the trains and buses there and back, and the best order of visits, so that every door is open when you arrive.

<img src="docs/images/demo.gif" width="320" align="right" alt="Recording: open a sealed ticket, then see the planned day as a transit line">

**Why another trip planner?** A journey planner needs a destination. A travel guide doesn't know that the museum closes at five and the last bus leaves at eight. A spontaneous day needs both answers at once.

**What makes it interesting technically**

- An exact optimiser chooses and orders the visits, and is tested against brute force.
- "Unknown" is a value. A place whose opening time or price is not confirmed is never planned, and facts expire after 270 days.
- Ideas are ranked without asking the timetable service. Only the trip you pick costs live questions, at most eight.
- Surprise mode seals a real, plannable day in a ticket.

*The recording shows demo mode: the connections and the weather are invented.*

<br clear="right">

## Try it offline

You need [uv](https://docs.astral.sh/uv/), Node.js 22 and Git. [TransitCore](https://github.com/rasty49/transitcore) is installed with it. No key, no account, no database.

```bash
cd backend
uv sync
uv run --env-file ../demo.env uvicorn wander.api:create_app --factory --port 8100
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3100>. The yellow banner reminds you that trains, buses and weather are invented. Places, opening times and prices come from the real catalogue. Only the map background needs the internet. Saved days last until you stop the backend.

**With real connections:** start the backend without `--env-file ../demo.env`.

**To save days:** copy `.env.example` to `.env`, choose a password for the two database lines and run `docker compose up -d` before you start the backend.

## What you get

![Ideas next to a map, demo mode](docs/images/ideas.jpg)

![Three phone screens: a trip, its timeline and a sealed ticket, demo mode](docs/images/phone.jpg)

## How the day is chosen

Visiting the best place first is the obvious method. It is often wrong: one big attraction can cost the whole morning.

![The same invented day planned greedily and exactly](docs/images/optimizer.svg)

Wander solves this as an orienteering problem with time windows, using OR-Tools CP-SAT. In 84 random problems with 8 places, the greedy method missed the best plan in 29 cases and reached 87 % of the best score on average. [How the optimiser works](docs/optimizer.md)

![Optimiser time and complete request time](docs/images/benchmark.svg)

- **The timetable dominates.** A trip needs three to four questions, one after the other. The optimiser takes about 30 ms.
- **For today's catalogue, CP-SAT is more than needed.** No destination has more than 4 places, and there trying every order is about 50 times faster. CP-SAT wins from about 6 places, which a day in a whole city would have.
- **Ideas are limited by one processor core.** Ten travellers at once wait 0.2 s.

Measured on one laptop in demo mode. The waiting time per question is set to 0.5 s and is not a measurement of any provider. Repeat it with `uv run python ../tools/benchmark.py`.

## How far you can trust the data

The catalogue has 47 destinations with 120 attractions. **AI agents collected it from official pages** in December 2026. No human has checked every entry. So:

| Safeguard | State |
|---|---|
| Source and date for every opening time and price | all |
| Second, independent reading that agreed | 65 of 120 attractions |
| Read once, or the readings differed | 55, marked in the app with "please check" |
| Opening time or price unknown, so never planned | 14 of these 55 |

[Rules for the data](docs/catalogue.md)

## Limitations

- **Not ready for a public website.** VRR asks for a registration first, Open-Meteo is free for non-commercial use only, and there is no limit on requests per visitor.
- **One destination per day.** Short trips can end early, and distant ones can mean more travelling than visiting. Wander says so.
- **Walking times are estimates** from straight lines, and hills are ignored.
- **Fares are unknown** without a Deutschlandticket. The ticket rules come from TransitCore and follow the official tariff of 8 December 2026. Where that is unclear, Wander says "not known".
- **Cancelled trains may not be recognised.** VRR's format for them is not verified. Check your connection before you leave.
- **Christmas Eve, New Year's Eve and many public holidays are unknown**, because most sources are silent about them.
- **No live updates** after planning. Check your connection on the day.

## Read more

| Document | Content |
|---|---|
| [Planning](docs/planning.md) | From wishes to a complete day |
| [Optimiser](docs/optimizer.md) | The model, the alternatives, the measurements |
| [Catalogue](docs/catalogue.md) | Rules for the data, how to add a place |
| [Architecture](docs/architecture.md) | Modules, decisions, failures, running it for real |
| [Changelog](CHANGELOG.md) | What changed |

## Test

```bash
cd backend && uv run pytest
cd frontend && npm test && npm run typecheck && npm run lint
```

The tests use an invented town and an invented railway. They never call real services.

## Licence

Code and catalogue texts: [MIT](LICENSE). The illustrations are drawn in code.

| Used data | Source and terms |
|---|---|
| Connections | [VRR](https://www.vrr.de), without guarantee. They are not stored after the day of the trip |
| Weather | [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use |
| Map | [OpenFreeMap](https://openfreemap.org), [OpenMapTiles](https://openmaptiles.org), data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL |
| Coordinates | [Wikidata](https://www.wikidata.org), CC0, and for 16 places [OpenStreetMap](https://www.openstreetmap.org/copyright), ODbL |
| Opening times and prices | Official pages, linked for each place |
| Fonts | Overpass and Barlow Condensed, SIL Open Font License 1.1 |
