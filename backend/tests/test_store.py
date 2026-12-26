"""Needs PostgreSQL, and writes to it, so use a separate database:

docker compose exec database createdb -U wander wander_test
WANDER_TEST_DATABASE_URL=postgresql://.../wander_test uv run pytest -m database
"""

from __future__ import annotations

import os
from datetime import timedelta

import pytest
from psycopg.types.json import Jsonb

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
    assert await store.get("'; DROP TABLE saved_days; --") is None
    assert await store.get(saved.id) is not None
    assert await store.delete(saved.id)
    assert not await store.delete(saved.id)
    assert await store.get(saved.id) is None


async def test_connections_and_home_stop_are_deleted_after_the_day() -> None:
    store = PostgresStore(os.environ["WANDER_TEST_DATABASE_URL"])
    await store.prepare()
    request = trip_request()
    trip = await plan_trip(town(), request, Weather(), Railway())
    saved = await store.save(request, trip)
    await store.forget(request.day)
    kept = await store.get(saved.id)
    assert kept is not None
    assert kept.trip == trip
    await store.forget(request.day + timedelta(days=1))
    over = await store.get(saved.id)
    assert over is not None
    assert (over.trip, over.request) == (None, None)
    assert over.memory.visits == ("Museum",)
    row = store._run("SELECT saved_days::text AS text FROM saved_days WHERE id = %s", saved.id)
    assert row is not None
    assert "Home Hbf" not in row["text"]
    await store.delete(saved.id)


async def test_a_plan_from_an_older_version_keeps_its_memory() -> None:
    store = PostgresStore(os.environ["WANDER_TEST_DATABASE_URL"])
    await store.prepare()
    request = trip_request()
    saved = await store.save(request, await plan_trip(town(), request, Weather(), Railway()))
    store._run("UPDATE saved_days SET trip = %s WHERE id = %s", Jsonb({"old": 1}), saved.id)
    loaded = await store.get(saved.id)
    assert loaded is not None
    assert loaded.trip is None
    assert loaded.memory == saved.memory
    await store.delete(saved.id)
