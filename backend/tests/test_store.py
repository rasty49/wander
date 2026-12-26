"""Needs PostgreSQL, and writes to it, so use a separate database:

docker compose exec database createdb -U wander wander_test
WANDER_TEST_DATABASE_URL=postgresql://.../wander_test uv run pytest -m database
"""

from __future__ import annotations

import os

import pytest

from tests.fakes import Railway, town, trip_request
from wander.planner import plan_trip
from wander.store import PostgresStore
from wander.weather import Weather

pytestmark = pytest.mark.database


async def test_an_adventure_survives_the_database_unchanged() -> None:
    store = PostgresStore(os.environ["WANDER_TEST_DATABASE_URL"])
    await store.prepare()
    await store.prepare()  # starting twice is harmless
    request = trip_request(interests=["history"])
    trip = await plan_trip(town(), request, Weather(), Railway())

    saved = await store.save(request, trip)
    loaded = await store.get(saved.id)
    assert loaded == saved
    assert loaded is not None
    assert loaded.trip == trip
    assert loaded.request == request
    assert len(saved.id) >= 20

    done = await store.complete(saved.id)
    assert done is not None
    assert done.completed_at is not None
    again = await store.complete(saved.id)
    assert again is not None
    assert again.completed_at == done.completed_at
    assert await store.get("'; DROP TABLE adventures; --") is None
    assert await store.get(saved.id) is not None
