from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from wander.catalogue import (
    Destination,
    Opening,
    OpenState,
    load,
    opening_on,
    public_holidays,
)

# SYNTHETIC example, not a real place.
ENTRY: dict[str, Any] = {
    "id": "example",
    "name": "Example Castle",
    "city": "Exampletown",
    "category": "castle",
    "lat": 51.5,
    "lon": 7.2,
    "tagline": "A castle for tests",
    "summary": "This castle exists only so that the tests have something to read.",
    "attractions": [
        {
            "id": "example-museum",
            "name": "Museum",
            "lat": 51.5,
            "lon": 7.2,
            "interests": ["history"],
            "indoor": True,
            "visit_minutes": 60,
            "summary": "A museum that nobody can visit.",
            "opening": {
                "status": "hours",
                "seasons": [
                    {"start": "04-01", "end": "10-31", "hours": {"sat": [["10:00", "18:00"]]}},
                    {"start": "11-01", "end": "03-31", "hours": {"sat": [["11:00", "13:00"], ["14:00", "16:00"]]}},
                ],
                "closed_on": ["12-24"],
                "closed_periods": [["2027-01-11", "2027-02-05"]],
            },
            "price": {"status": "paid", "adult_cents": 800, "student_cents": 500},
            "sources": [{"url": "https://example.org", "covers": ["opening", "price"], "checked": "2026-12-26"}],
        }
    ],
}  # fmt: skip


def changed(**values: Any) -> dict[str, Any]:
    entry = copy.deepcopy(ENTRY)
    entry["attractions"][0].update(values)
    return entry


@pytest.fixture
def opening() -> Opening:
    return Destination.model_validate(ENTRY).attractions[0].opening


@pytest.mark.parametrize(
    ("day", "state", "periods"),
    [
        (date(2027, 1, 2), OpenState.OPEN, ((660, 780), (840, 960))),  # season across New Year
        (date(2027, 5, 8), OpenState.OPEN, ((600, 1080),)),
        (date(2027, 1, 3), OpenState.CLOSED, ()),  # Sunday is not listed
        (date(2027, 1, 16), OpenState.CLOSED, ()),  # announced closure
        (date(2026, 12, 24), OpenState.CLOSED, ()),
        (date(2027, 5, 1), OpenState.UNKNOWN, ()),  # holiday on a Saturday, source is silent
    ],
)
def test_opening_on_a_day(
    opening: Opening, day: date, state: OpenState, periods: tuple[tuple[int, int], ...]
) -> None:
    assert opening_on(opening, day) == (state, periods)


def test_unknown_hours_stay_unknown_and_open_places_have_all_day() -> None:
    day = date(2027, 1, 2)
    assert opening_on(Opening(status="unknown"), day) == (OpenState.UNKNOWN, ())
    assert opening_on(Opening(status="always"), day) == (OpenState.OPEN, ((0, 1440),))


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"sources": [{"url": "https://example.org", "covers": ["price"], "checked": "2026-12-26"}]}, "opening times need a source"),
        ({"sources": [{"url": "https://example.org", "covers": ["opening"], "checked": "2026-12-26"}]}, "price needs a source"),
        ({"price": {"status": "paid"}}, "needs adult_cents"),
        ({"price": {"status": "free", "student_cents": 0}}, "only paid"),
        ({"opening": {"status": "hours"}}, "needs seasons"),
        ({"opening": {"status": "hours", "seasons": [{"start": "01-01", "end": "12-31", "hours": {"sat": [["18:00", "10:00"]]}}]}}, "open before it closes"),
        ({"surprise": 1}, "Extra inputs"),
    ],
)  # fmt: skip
def test_unsourced_or_inconsistent_facts_are_rejected(values: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Destination.model_validate(changed(**values))


def test_names_must_be_unique_across_files(tmp_path: Path) -> None:
    for name in ("a", "b"):
        (tmp_path / f"{name}.json").write_text(json.dumps([ENTRY]), encoding="utf-8")
    with pytest.raises(ValueError, match="used twice"):
        load(tmp_path)


def test_public_holidays() -> None:
    days = public_holidays(2027)
    assert {date(2027, 3, 26), date(2027, 3, 29), date(2027, 5, 6), date(2027, 5, 27)} <= days
    assert date(2027, 1, 6) not in days  # Epiphany is no holiday in NRW
    assert len(days) == 11


def test_the_first_matching_season_wins() -> None:
    """Special days are listed before the season that contains them."""
    week = {day: [["10:00", "18:00"]] for day in ("fri", "sat")}
    special = {"start": "05-08", "end": "05-08", "hours": {"sat": [["12:00", "14:00"]]}}
    values = {
        "status": "hours",
        "seasons": [special, {"start": "01-01", "end": "12-31", "hours": week}],
    }
    assert opening_on(Opening.model_validate(values), date(2027, 5, 8))[1] == ((720, 840),)


def whole_year(**values: Any) -> Opening:
    week = {day: [["10:00", "18:00"]] for day in ("tue", "wed", "thu", "fri", "sat", "sun")}
    seasons = [{"start": "01-01", "end": "12-31", "hours": week}]
    return Opening.model_validate({"status": "hours", "seasons": seasons} | values)


@pytest.mark.parametrize(
    ("opening", "day", "state"),
    [
        (whole_year(holidays="closed"), date(2027, 10, 3), "closed"),
        (whole_year(holidays="normal"), date(2027, 10, 3), "open"),
        # Easter Monday: normal hours would say closed, but many places open then.
        (whole_year(holidays="normal"), date(2027, 3, 29), "unknown"),
        (whole_year(holidays="normal"), date(2027, 4, 5), "closed"),
        # Christmas Eve is no public holiday, and a normal week does not describe it.
        (whole_year(), date(2027, 12, 24), "unknown"),
        (whole_year(), date(2027, 12, 31), "unknown"),
        (whole_year(closed_on=["12-24"]), date(2027, 12, 24), "closed"),
        (whole_year(valid_until="2027-11-28"), date(2027, 11, 28), "open"),
        (whole_year(valid_until="2027-11-28"), date(2027, 11, 30), "unknown"),
    ],
)
def test_silence_is_not_a_fact(opening: Opening, day: date, state: str) -> None:
    assert opening_on(opening, day)[0] == state


def test_facts_expire() -> None:
    """Checked on 26 December 2026, trusted for 270 days."""
    place = Destination.model_validate(changed(opening=whole_year().model_dump())).attractions[0]
    last, later = date(2027, 9, 22), date(2027, 9, 23)
    assert place.opening_on(last)[0] is OpenState.OPEN
    assert place.opening_on(later)[0] is OpenState.UNKNOWN
    assert place.cost_on(last, student=False) == 800
    assert place.cost_on(later, student=False) is None


def test_a_price_can_end_earlier() -> None:
    price = {"status": "paid", "adult_cents": 1700, "valid_until": "2027-04-05"}
    place = Destination.model_validate(changed(price=price)).attractions[0]
    assert place.cost_on(date(2027, 4, 5), student=True) == 1700
    assert place.cost_on(date(2027, 4, 6), student=True) is None


def test_a_free_street_stays_free() -> None:
    street = changed(opening={"status": "always"}, price={"status": "free"})
    place = Destination.model_validate(street).attractions[0]
    assert place.opening_on(date(2030, 7, 6))[0] is OpenState.OPEN
    assert place.cost_on(date(2030, 7, 6), student=False) == 0


def test_a_missing_catalogue_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No destinations"):
        load(tmp_path)
