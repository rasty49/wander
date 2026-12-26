"""What a traveller can ask for."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from wander.catalogue import Interest
from wander.geo import BERLIN, Point


class Ticket(StrEnum):
    DEUTSCHLANDTICKET = "deutschlandticket"
    NONE = "none"


class Activity(StrEnum):
    EASY = "easy"
    NORMAL = "normal"
    ACTIVE = "active"

    @property
    def max_walking(self) -> int:
        """Minutes of walking between attractions. Walks inside an attraction do not count."""
        return {"easy": 40, "normal": 75, "active": 130}[self.value]


class Origin(BaseModel):
    model_config = ConfigDict(frozen=True)

    stop_id: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=120)
    lat: float = Field(ge=47, le=55.1)
    lon: float = Field(ge=5.8, le=15.1)

    @property
    def point(self) -> Point:
        return self.lat, self.lon


class TripRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    origin: Origin
    day: date
    depart: time
    return_by: time
    budget_cents: int = Field(ge=0, le=100_000)
    """For admissions and anything else on top of the ticket."""
    ticket: Ticket = Ticket.DEUTSCHLANDTICKET
    student: bool = False
    interests: frozenset[Interest] = frozenset()
    """Empty means: open to anything."""
    activity: Activity = Activity.NORMAL

    @model_validator(mode="after")
    def _long_enough(self) -> Self:
        if self.return_by <= self.depart:
            raise ValueError("Wander plans days that end before midnight.")
        if self.latest_return - self.earliest_departure < timedelta(hours=3):
            raise ValueError("A trip needs at least three hours.")
        return self

    @property
    def earliest_departure(self) -> datetime:
        return datetime.combine(self.day, self.depart, tzinfo=BERLIN)

    @property
    def latest_return(self) -> datetime:
        return datetime.combine(self.day, self.return_by, tzinfo=BERLIN)
