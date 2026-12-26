from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.fakes import Railway, attraction, town, trip_request
from wander.api import create_app
from wander.config import Settings
from wander.planner import Trip
from wander.requests import TripRequest
from wander.store import Adventure
from wander.weather import WeatherService


class MemoryStore:
    def __init__(self) -> None:
        self.items: dict[str, Adventure] = {}

    async def save(self, request: TripRequest, trip: Trip) -> Adventure:
        item = Adventure(id="abc", request=request, trip=trip, created_at=datetime.now(UTC))
        self.items[item.id] = item
        return item

    async def get(self, adventure_id: str) -> Adventure | None:
        return self.items.get(adventure_id)

    async def complete(self, adventure_id: str) -> Adventure | None:
        if adventure_id in self.items:
            done = self.items[adventure_id].model_copy(update={"completed_at": datetime.now(UTC)})
            self.items[adventure_id] = done
        return self.items.get(adventure_id)


def offline_weather() -> WeatherService:
    return WeatherService(
        httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    )


@pytest.fixture
def railway() -> Railway:
    return Railway()


@pytest.fixture
def client(railway: Railway) -> Iterator[TestClient]:
    places = [town(), town(attraction("park"), id="other")]
    app = create_app(
        destinations=places, gateway=railway, weather=offline_weather(),
        store=MemoryStore(), settings=Settings(database_url=""),
    )  # fmt: skip
    with TestClient(app) as browser:
        yield browser


def body(**values: Any) -> dict[str, Any]:
    return trip_request(**values).model_dump(mode="json")


def test_ideas_never_ask_the_transport_provider(client: TestClient, railway: Railway) -> None:
    reply = client.post("/api/ideas", json=body())
    assert reply.status_code == 200
    assert reply.json()["considered"] == 2
    assert len(reply.json()["ideas"]) == 2
    client.post("/api/surprise", json={"request": body(), "seed": 3})
    assert railway.requests == []


def test_trip_can_be_planned_saved_and_completed(client: TestClient) -> None:
    trip = client.post("/api/trips", json={"request": body(), "destination_id": "town"})
    assert trip.status_code == 200, trip.text
    saved = client.post("/api/adventures", json={"request": body(), "trip": trip.json()})
    assert saved.status_code == 201, saved.text
    address = f"/api/adventures/{saved.json()['id']}"
    assert client.get(address).json()["completed_at"] is None
    assert client.post(f"{address}/completed").json()["completed_at"]
    assert client.get("/api/adventures/wrong").status_code == 404
    assert client.post("/api/adventures/wrong/completed").status_code == 404


def test_surprise_avoids_what_was_seen(client: TestClient) -> None:
    reply = client.post("/api/surprise", json={"request": body(), "exclude": ["town"]})
    assert reply.json()["destination"]["id"] == "other"
    reply = client.post("/api/surprise", json={"request": body(), "exclude": ["town", "other"]})
    assert reply.status_code == 409


def test_errors_are_readable(client: TestClient, railway: Railway) -> None:
    choice = {"request": body(budget_cents=0), "destination_id": "town"}
    reply = client.post("/api/trips", json=choice)
    assert reply.status_code == 409
    assert "No visit" in reply.json()["detail"]
    assert client.post("/api/trips", json=choice | {"destination_id": "x"}).status_code == 404
    assert client.post("/api/ideas", json=body() | {"return_by": "09:00"}).status_code == 422
    railway.offline = True
    reply = client.post("/api/trips", json={"request": body(), "destination_id": "town"})
    assert reply.status_code == 503
    assert "offline" not in reply.json()["detail"]  # no internal details
    assert client.get("/api/stops", params={"q": "Home"}).status_code == 503


def test_stop_search_and_health(client: TestClient) -> None:
    assert client.get("/api/stops", params={"q": "home"}).json()[0]["name"] == "Home Hbf"
    assert client.get("/api/stops", params={"q": "h"}).status_code == 422
    assert client.get("/api/health").json() == {"status": "ok", "destinations": 2, "saving": True}
    assert len(client.get("/api/destinations").json()) == 2


def test_everything_but_saving_works_without_a_database() -> None:
    app = create_app(
        destinations=[town()], gateway=Railway(), weather=offline_weather(),
        settings=Settings(database_url=""),
    )  # fmt: skip
    with TestClient(app) as browser:
        assert browser.get("/api/health").json()["saving"] is False
        trip = browser.post("/api/trips", json={"request": body(), "destination_id": "town"}).json()
        reply = browser.post("/api/adventures", json={"request": body(), "trip": trip})
        assert reply.status_code == 503
