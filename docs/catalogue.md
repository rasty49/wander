# The catalogue

Destinations are JSON files in `data/destinations/`. Check them with:

```bash
cd backend
uv run python -m wander.catalogue
```

## "Unknown" is a value

A missing opening time could mean closed, open or an error. Wander has a third state, `unknown`. An unknown place is never planned, but it is shown with the reason. A default such as "probably open" would be invisible until someone stands at a locked door.

Wander treats a fact as unknown in these cases:

| Case | Why |
|---|---|
| The source does not say | Never guess |
| The source was read more than 270 days before the trip | Opening times and prices change every year |
| The day is after `valid_until` | An exhibition ends, or a price is announced only until then |
| Public holiday, and the source is silent | Many places close, others open |
| Public holiday on a day that is normally closed | Many museums open on Easter Monday, for example |
| 24 or 31 December without its own rule | No public holidays, but few places keep normal hours |

The last three rules sometimes leave out a place that is open. That is the cheaper mistake.

Streets, lakes and trails without closing times do not expire.

## How the entries were checked

AI agents collected the facts from official pages. A second reader then got only the addresses and the questions, not our values, so that it could not simply agree. It read 88 attractions.

- For 65 of them, the facts matched, or the only difference is harmless: we count a full price where a reduction may exist, or list the last tour differently. They carry the date in `confirmed`.
- The rest stays without that mark: pages that blocked the reader, that contradict each other, or that leave room for interpretation.
- The comparison led to corrections, for example a museum price, the end of an exhibition and the hours of a mill that turned out to be those of its shop.

Both readers were AI agents and can share a misunderstanding. A mark means "read twice", not "guaranteed". The app links every source.

## Rules for new entries

1. **Never guess.** Use `"unknown"`.
2. **Use official pages** for opening times and prices: the museum, castle, city or park itself. Travel blogs, review sites and search snippets are not enough.
3. **Read the page itself** and record its address and the date.
4. **Write summaries in your own words.**
5. **Take coordinates** from Wikidata, OpenStreetMap or the official page, and record the source.
6. **`visit_minutes` is our own estimate.** Everything else in `opening` and `price` is a fact with a source.
7. **`always` is only for outdoor places** without closing times.

The loader rejects facts without a source, paid places without a price, periods that end before they start, and unknown fields.

## Example

```json
[
  {
    "id": "example-castle",
    "name": "Example Castle",
    "city": "Exampletown",
    "category": "castle",
    "lat": 51.5, "lon": 7.2,
    "tagline": "A moated castle with a tiny museum",
    "summary": "Two or three sentences on why the trip is worth it.",
    "attractions": [
      {
        "id": "example-castle-museum",
        "name": "Castle museum",
        "lat": 51.5, "lon": 7.2,
        "interests": ["history", "architecture"],
        "indoor": true,
        "visit_minutes": 75,
        "summary": "What you see there, in one or two sentences.",
        "opening": {
          "status": "hours",
          "seasons": [
            {"start": "04-01", "end": "10-31", "hours": {"tue": [["10:00", "18:00"]], "sat": [["10:00", "18:00"]]}},
            {"start": "11-01", "end": "03-31", "hours": {"sat": [["11:00", "16:00"]]}}
          ],
          "closed_on": ["12-24", "12-25"],
          "closed_periods": [["2027-01-11", "2027-02-05"]],
          "holidays": "unknown",
          "last_admission_minutes": 30,
          "note": ""
        },
        "price": {"status": "paid", "adult_cents": 800, "student_cents": 500, "note": "Student card needed"},
        "sources": [
          {"url": "https://example.org/visit", "covers": ["opening", "price"], "checked": "2026-12-26"},
          {"url": "https://www.wikidata.org/wiki/Q42", "covers": ["location"], "checked": "2026-12-26"}
        ]
      }
    ]
  }
]
```

| Field | Values |
|---|---|
| `category` | castle, old_town, museum, industry, nature, lake, culture, unusual |
| `interests` | history, art, science, architecture, industry, nature, hiking, water, views, unusual |
| `opening.status` | always, hours, unknown |
| `opening.seasons` | The first season that contains the day counts, so list special days first |
| `opening.holidays` | normal, closed, unknown |
| `opening.valid_until`, `price.valid_until` | Optional last day |
| `price.status` | free, paid, unknown |
| `confirmed` | Optional date of a second, independent reading |

For guided tours, enter each tour as its own period, from its start to its end. A free price also needs a source.
