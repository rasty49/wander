"""The catalogue of destinations.

A destination is an area you travel to. It holds one or more attractions within walking
distance of each other. Facts that change, meaning opening times and prices, need a source
and a date. What is not known is marked unknown. It is never guessed. Facts also expire,
because opening times and prices change.

Check the files with ``python -m wander.catalogue``.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

DATA = Path(__file__).resolve().parents[3] / "data" / "destinations"
TRUST = timedelta(days=270)
"""Opening times and prices older than this count as unknown."""
SILENT_DAYS = ("12-24", "12-31")
"""No public holidays, but many places close early. A normal week does not cover them."""
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
MonthDay = Annotated[str, StringConstraints(pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")]
Clock = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$|^24:00$")]
Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Category(StrEnum):
    CASTLE = "castle"
    OLD_TOWN = "old_town"
    MUSEUM = "museum"
    INDUSTRY = "industry"
    NATURE = "nature"
    LAKE = "lake"
    CULTURE = "culture"
    UNUSUAL = "unusual"


class Interest(StrEnum):
    HISTORY = "history"
    ART = "art"
    SCIENCE = "science"
    ARCHITECTURE = "architecture"
    INDUSTRY = "industry"
    NATURE = "nature"
    HIKING = "hiking"
    WATER = "water"
    VIEWS = "views"
    UNUSUAL = "unusual"


class Source(_Model):
    url: HttpUrl
    covers: frozenset[Literal["opening", "price", "location", "facts"]] = Field(min_length=1)
    checked: date


class Season(_Model):
    """Weekly hours between two days of the year, both included. May cross New Year."""

    start: MonthDay
    end: MonthDay
    hours: dict[Weekday, tuple[tuple[Clock, Clock], ...]]
    """A weekday that is missing is a closed day."""

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        for periods in self.hours.values():
            if any(minutes(opens) >= minutes(closes) for opens, closes in periods):
                raise ValueError("a period must open before it closes")
        return self

    def covers(self, day: date) -> bool:
        key = f"{day:%m-%d}"
        if self.start <= self.end:
            return self.start <= key <= self.end
        return key >= self.start or key <= self.end

    @property
    def days(self) -> int:
        start, end = (date.fromisoformat(f"2028-{key}") for key in (self.start, self.end))
        return (end - start).days % 366 + 1


class Opening(_Model):
    status: Literal["always", "hours", "unknown"]
    """``always``: an outdoor place or street without closing times."""
    seasons: tuple[Season, ...] = ()
    closed_on: tuple[MonthDay, ...] = ()
    """Days of the year on which the source says it is closed."""
    closed_periods: tuple[tuple[date, date], ...] = ()
    """Announced closures, such as renovation. Both ends included."""
    holidays: Literal["normal", "closed", "unknown"] = "unknown"
    """What the source says about public holidays not listed in ``closed_on``."""
    valid_until: date | None = None
    """Last day for which the source gives these hours, such as the end of an exhibition."""
    last_admission_minutes: int = Field(default=0, ge=0, le=240)
    """Last admission this long before closing."""
    note: str = ""

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if (self.status == "hours") != bool(self.seasons):
            raise ValueError("'hours' needs seasons, the other states must have none")
        return self


class Price(_Model):
    status: Literal["free", "paid", "unknown"]
    adult_cents: int | None = Field(default=None, ge=0)
    student_cents: int | None = Field(default=None, ge=0)
    """Regular price for university students. ``None`` if the source names none."""
    valid_until: date | None = None
    """Last day for which the source gives this price."""
    note: str = ""

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if (self.status == "paid") != (self.adult_cents is not None):
            raise ValueError("'paid' needs adult_cents, the other states must have none")
        if self.status != "paid" and self.student_cents is not None:
            raise ValueError("only paid attractions have a student price")
        return self


class Attraction(_Model):
    id: Slug
    name: str
    lat: float = Field(ge=50.3, le=52.6)
    lon: float = Field(ge=5.8, le=9.5)
    interests: frozenset[Interest] = Field(min_length=1)
    indoor: bool
    visit_minutes: int = Field(ge=15, le=300)
    """Our own estimate of a normal visit, not a fact from the source."""
    summary: str = Field(min_length=20, max_length=240)
    opening: Opening
    price: Price
    sources: tuple[Source, ...] = Field(min_length=1)
    confirmed: date | None = None
    """When a second, independent reading of the sources gave the same facts."""

    @model_validator(mode="after")
    def _sourced(self) -> Self:
        covered = {topic for source in self.sources for topic in source.covers}
        if self.opening.status != "unknown" and "opening" not in covered:
            raise ValueError(f"{self.id}: opening times need a source")
        if self.price.status != "unknown" and "price" not in covered:
            raise ValueError(f"{self.id}: the price needs a source")
        return self

    def opening_on(self, day: date) -> tuple[OpenState, tuple[tuple[int, int], ...]]:
        if self.opening.status == "hours" and day > self._checked("opening") + TRUST:
            return OpenState.UNKNOWN, ()
        return opening_on(self.opening, day)

    def cost_on(self, day: date, *, student: bool) -> int | None:
        """What a visit costs in cents. ``None`` means that nobody knows."""
        price = self.price
        if price.status == "free" and self.opening.status == "always":
            return 0  # a street or a landscape
        if price.status == "unknown" or day > self._checked("price") + TRUST:
            return None
        if price.valid_until is not None and day > price.valid_until:
            return None
        if price.status == "free":
            return 0
        if student and price.student_cents is not None:
            return price.student_cents
        return price.adult_cents

    def _checked(self, topic: str) -> date:
        return min(source.checked for source in self.sources if topic in source.covers)


class Destination(_Model):
    id: Slug
    name: str
    city: str
    category: Category
    lat: float = Field(ge=50.3, le=52.6)
    lon: float = Field(ge=5.8, le=9.5)
    """Where the visit starts. Journeys are planned to this point."""
    tagline: str = Field(min_length=10, max_length=80)
    summary: str = Field(min_length=40, max_length=400)
    attractions: tuple[Attraction, ...] = Field(min_length=1, max_length=8)


def load(folder: Path = DATA) -> tuple[Destination, ...]:
    """Read and check all files. Names must be unique across files."""
    if not any(folder.glob("*.json")):
        raise FileNotFoundError(f"No destinations in {folder}. Run Wander from its repository.")
    found: list[Destination] = []
    for path in sorted(folder.glob("*.json")):
        for entry in json.loads(path.read_text(encoding="utf-8")):
            found.append(Destination.model_validate(entry))
    ids = [item.id for item in found] + [a.id for item in found for a in item.attractions]
    repeated = {name for name in ids if ids.count(name) > 1}
    if repeated:
        raise ValueError(f"ids used twice: {sorted(repeated)}")
    return tuple(found)


class OpenState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"


def opening_on(opening: Opening, day: date) -> tuple[OpenState, tuple[tuple[int, int], ...]]:
    """Opening periods of one day in minutes after midnight, or why there are none."""
    key = f"{day:%m-%d}"
    if any(start <= day <= end for start, end in opening.closed_periods):
        return OpenState.CLOSED, ()
    if key in opening.closed_on:
        return OpenState.CLOSED, ()
    if opening.status == "always":
        return OpenState.OPEN, ((0, 24 * 60),)
    if opening.status == "unknown":
        return OpenState.UNKNOWN, ()
    if opening.valid_until is not None and day > opening.valid_until:
        return OpenState.UNKNOWN, ()
    holiday = day in public_holidays(day.year)
    if holiday and opening.holidays != "normal":
        closed = opening.holidays == "closed"
        return (OpenState.CLOSED if closed else OpenState.UNKNOWN), ()
    for season in opening.seasons:
        if season.covers(day):
            if key in SILENT_DAYS and season.days > 31:
                return OpenState.UNKNOWN, ()
            periods = season.hours.get(WEEKDAYS[day.weekday()], ())  # type: ignore[call-overload]
            if not periods:
                # Many museums open on a holiday that falls on their closing day.
                return (OpenState.UNKNOWN if holiday else OpenState.CLOSED), ()
            return OpenState.OPEN, tuple((minutes(a), minutes(b)) for a, b in periods)
    return OpenState.UNKNOWN, ()


def public_holidays(year: int) -> frozenset[date]:
    """Public holidays in North Rhine-Westphalia."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (a + 11 * h) // 319
    r = (2 * e + 2 * i - k - h + m + 32) % 7
    month = (h - m + r + 90) // 25
    easter = date(year, month, (h - m + r + month + 19) % 32)
    fixed = ((1, 1), (5, 1), (10, 3), (11, 1), (12, 25), (12, 26))
    moving = (
        -2,
        1,
        39,
        50,
        60,
    )  # Good Friday to Corpus Christi
    return frozenset(date(year, *day) for day in fixed) | {
        easter + timedelta(days=days) for days in moving
    }


def minutes(clock: str) -> int:
    hours, rest = clock.split(":")
    return int(hours) * 60 + int(rest)


def main() -> None:
    """Report problems per file, so that editors see all of them at once."""
    failed = False
    for path in sorted(DATA.glob("*.json")):
        entries = json.loads(path.read_text(encoding="utf-8"))
        for entry in entries:
            try:
                Destination.model_validate(entry)
            except ValueError as error:
                failed = True
                print(f"{path.name}, {entry.get('id')}: {error}")
        print(f"{path.name}: {len(entries)} destinations")
    if not failed:
        load()
    sys.exit(failed)


if __name__ == "__main__":
    main()
