# How to add a destination

Files are in `data/destinations/`. Check them with:

```bash
cd backend
uv run python -m wander.catalogue
```

## Rules

1. **Never guess.** If the official site does not state an opening time or a price, use `"unknown"`.
2. **Use official pages** for opening times and prices: the museum, castle, city or park itself. Travel blogs, review sites and search snippets are not enough.
3. **Read the page itself** and record its address and the date.
4. **Write summaries in your own words.** Do not copy text.
5. **Take coordinates** from Wikidata, OpenStreetMap or the official page, and record the source.
6. `visit_minutes` is our own estimate.
7. `always` is only for outdoor places without closing times, such as an old town, a lake or a public trail.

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
| `opening.holidays` | normal, closed, unknown |
| `price.status` | free, paid, unknown |

A free price also needs a source. For a street, lake or public trail, the official page that describes it as openly accessible is enough.
