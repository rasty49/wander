"""Saved adventures in PostgreSQL.

There are no user accounts. Whoever knows the random id of an adventure can open it, so the
ids are long and the browser keeps its own list.
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import datetime
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from wander.planner import Trip
from wander.requests import TripRequest

SCHEMA = """
CREATE TABLE IF NOT EXISTS adventures (
    id text PRIMARY KEY,
    destination_id text NOT NULL,
    day date NOT NULL,
    request jsonb NOT NULL,
    trip jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
)"""


class Adventure(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    request: TripRequest
    trip: Trip
    created_at: datetime
    completed_at: datetime | None = None


class AdventureStore(Protocol):
    async def save(self, request: TripRequest, trip: Trip) -> Adventure: ...
    async def get(self, adventure_id: str) -> Adventure | None: ...
    async def complete(self, adventure_id: str) -> Adventure | None: ...


class PostgresStore:
    """Opens one short connection per call. Enough for a small app, and simple.

    Calls run in a thread, because psycopg's async mode does not work with the standard
    event loop on Windows.
    """

    def __init__(self, url: str) -> None:
        self._url = url

    async def prepare(self) -> None:
        await asyncio.to_thread(self._run, SCHEMA)

    async def save(self, request: TripRequest, trip: Trip) -> Adventure:
        row = await self._one(
            """INSERT INTO adventures (id, destination_id, day, request, trip)
            VALUES (%s, %s, %s, %s, %s) RETURNING *""",
            secrets.token_urlsafe(16),
            trip.destination.id,
            request.day,
            Jsonb(request.model_dump(mode="json")),
            Jsonb(trip.model_dump(mode="json")),
        )
        assert row is not None
        return row

    async def get(self, adventure_id: str) -> Adventure | None:
        return await self._one("SELECT * FROM adventures WHERE id = %s", adventure_id)

    async def complete(self, adventure_id: str) -> Adventure | None:
        return await self._one(
            """UPDATE adventures SET completed_at = coalesce(completed_at, now())
            WHERE id = %s RETURNING *""",
            adventure_id,
        )

    async def _one(self, query: str, *values: Any) -> Adventure | None:
        row = await asyncio.to_thread(self._run, query, *values)
        return None if row is None else Adventure.model_validate(row)

    def _run(self, query: str, *values: Any) -> dict[str, Any] | None:
        with psycopg.connect(self._url, connect_timeout=5, row_factory=dict_row) as connection:
            cursor = connection.execute(query, values)
            return cursor.fetchone() if cursor.description else None
