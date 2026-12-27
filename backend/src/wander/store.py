"""Saved days in PostgreSQL.

There are no user accounts. Whoever knows the random id of a day can open it, so the ids are
long and the browser keeps its own list.

Once the day is over, its connections and the home stop are deleted. The timetable data is
not ours to keep, and nobody needs to know where a trip began. The memory of the day stays.
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import UTC, date, datetime
from typing import Any, Protocol, Self

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, ValidationError

from wander.catalogue import Category
from wander.geo import BERLIN
from wander.planner import Trip
from wander.requests import TripRequest

SCHEMA = """
CREATE TABLE IF NOT EXISTS saved_days (
    id text PRIMARY KEY,
    day date NOT NULL,
    memory jsonb NOT NULL,
    request jsonb,
    trip jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
)"""
FORGET = """
UPDATE saved_days SET request = NULL, trip = NULL
WHERE day < %s AND (request IS NOT NULL OR trip IS NOT NULL)"""


class StoreUnavailable(Exception):
    """The database does not answer."""


class Memory(BaseModel):
    """What stays after the day is over."""

    model_config = ConfigDict(frozen=True)

    name: str
    city: str
    category: Category
    visits: tuple[str, ...]
    admissions_cents: int

    @classmethod
    def of(cls, trip: Trip) -> Self:
        return cls(
            name=trip.destination.name,
            city=trip.destination.city,
            category=trip.destination.category,
            visits=tuple(stay.attraction.name for stay in trip.stays),
            admissions_cents=trip.costs.admissions_cents,
        )


class Adventure(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    day: date
    memory: Memory
    request: TripRequest | None = None
    trip: Trip | None = None
    """The full plan, until the day is over."""
    created_at: datetime
    completed_at: datetime | None = None


class AdventureStore(Protocol):
    async def save(self, request: TripRequest, trip: Trip) -> Adventure: ...
    async def get(self, adventure_id: str) -> Adventure | None: ...
    async def complete(self, adventure_id: str) -> Adventure | None: ...
    async def delete(self, adventure_id: str) -> bool: ...


class MemoryStore:
    """For demo mode, so that saving can be tried without a database.

    Everything is gone when the server stops.
    """

    def __init__(self) -> None:
        self._days: dict[str, Adventure] = {}

    async def save(self, request: TripRequest, trip: Trip) -> Adventure:
        saved = Adventure(
            id=secrets.token_urlsafe(16),
            day=request.day,
            memory=Memory.of(trip),
            request=request,
            trip=trip,
            created_at=datetime.now(UTC),
        )
        self._days[saved.id] = saved
        return saved

    async def get(self, adventure_id: str) -> Adventure | None:
        return self._days.get(adventure_id)

    async def complete(self, adventure_id: str) -> Adventure | None:
        saved = self._days.get(adventure_id)
        if saved is not None and saved.completed_at is None:
            saved = saved.model_copy(update={"completed_at": datetime.now(UTC)})
            self._days[adventure_id] = saved
        return saved

    async def delete(self, adventure_id: str) -> bool:
        return self._days.pop(adventure_id, None) is not None


class PostgresStore:
    """Opens one short connection per call. Enough for a small app, and simple.

    Calls run in a thread, because psycopg's async mode does not work with the standard
    event loop on Windows.
    """

    def __init__(self, url: str) -> None:
        self._url = url

    async def prepare(self) -> None:
        await asyncio.to_thread(self._run, SCHEMA)
        await self.forget()

    async def forget(self, today: date | None = None) -> None:
        """Delete the connections and home stops of days that are over."""
        await asyncio.to_thread(self._run, FORGET, today or datetime.now(BERLIN).date())

    async def save(self, request: TripRequest, trip: Trip) -> Adventure:
        row = await self._one(
            """INSERT INTO saved_days (id, day, memory, request, trip)
            VALUES (%s, %s, %s, %s, %s) RETURNING *""",
            secrets.token_urlsafe(16),
            request.day,
            Jsonb(Memory.of(trip).model_dump(mode="json")),
            Jsonb(request.model_dump(mode="json")),
            Jsonb(trip.model_dump(mode="json")),
        )
        assert row is not None
        return row

    async def get(self, adventure_id: str) -> Adventure | None:
        return await self._one("SELECT * FROM saved_days WHERE id = %s", adventure_id)

    async def complete(self, adventure_id: str) -> Adventure | None:
        return await self._one(
            """UPDATE saved_days SET completed_at = coalesce(completed_at, now())
            WHERE id = %s RETURNING *""",
            adventure_id,
        )

    async def delete(self, adventure_id: str) -> bool:
        query = "DELETE FROM saved_days WHERE id = %s RETURNING id"
        return await asyncio.to_thread(self._run, query, adventure_id) is not None

    async def _one(self, query: str, *values: Any) -> Adventure | None:
        await self.forget()
        row = await asyncio.to_thread(self._run, query, *values)
        if row is None:
            return None
        try:
            return Adventure.model_validate(row)
        except ValidationError:
            # Saved by an older version of Wander. The plan is unreadable, the memory is not.
            return Adventure.model_validate(row | {"request": None, "trip": None})

    def _run(self, query: str, *values: Any) -> dict[str, Any] | None:
        try:
            with psycopg.connect(self._url, connect_timeout=5, row_factory=dict_row) as connection:
                cursor = connection.execute(query, values)
                return cursor.fetchone() if cursor.description else None
        except psycopg.OperationalError as error:
            raise StoreUnavailable("The database does not answer") from error
