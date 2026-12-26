from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from transitcore import Settings as TransitSettings
from transitcore import TransitClient

from tests.fakes import Railway, at, attraction, town, trip_request
from wander.api import create_app
from wander.config import Settings
from wander.planner import Trip
from wander.requests import TripRequest
from wander.store import Adventure, Memory, PostgresStore
from wander.weather import WeatherService


class MemoryStore:
    def __init__(self) -> None:
        self.items: dict[str, Adventure] = {}

    async def save(self, request: TripRequest, trip: Trip) -> Adventure:
        item = Adventure(
            id="abc", day=request.day, memory=Memory.of(trip), request=request, trip=trip,
            created_at=datetime.now(UTC),
        )  # fmt: skip
        self.items[item.id] = item
        return item

    async def get(self, adventure_id: str) -> Adventure | None:
        return self.items.get(adventure_id)

    async def complete(self, adventure_id: str) -> Adventure | None:
        if adventure_id in self.items:
            done = self.items[adventure_id].model_copy(update={"completed_at": datetime.now(UTC)})
            self.items[adventure_id] = done
        return self.items.get(adventure_id)

    async def delete(self, adventure_id: str) -> bool:
        return self.items.pop(adventure_id, None) is not None


def two_days_before() -> datetime:
    return at("12:00", date(2026, 12, 31))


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
        store=MemoryStore(), settings=Settings(database_url=""), clock=two_days_before,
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
    planned = trip.json()
    saved = client.post("/api/adventures", json={"plan_id": planned["plan_id"]})
    assert saved.status_code == 201, saved.text
    assert saved.json()["trip"] == planned["trip"]
    assert saved.json()["memory"]["visits"] == ["Museum"]
    address = f"/api/adventures/{saved.json()['id']}"
    assert client.get(address).json()["completed_at"] is None
    assert client.post(f"{address}/completed").json()["completed_at"]
    assert client.get("/api/adventures/wrong").status_code == 404
    assert client.post("/api/adventures/wrong/completed").status_code == 404
    assert client.delete(address).status_code == 204
    assert client.delete(address).status_code == 404
    assert client.get(address).status_code == 404


def test_only_trips_planned_here_can_be_saved(client: TestClient) -> None:
    """Anyone could otherwise publish invented plans under this address."""
    assert client.post("/api/adventures", json={"plan_id": "invented"}).status_code == 410
    assert client.post("/api/adventures", json={"request": body(), "trip": {}}).status_code == 422


def test_days_that_cannot_be_planned(client: TestClient) -> None:
    for day, text in (
        (date(2026, 12, 31), "passed"),
        (date(2020, 1, 4), "passed"),
        (date(2028, 1, 8), "far ahead"),
    ):
        for path, json in (
            ("ideas", body(day=day)),
            ("surprise", {"request": body(day=day)}),
            ("trips", {"request": body(day=day), "destination_id": "town"}),
        ):
            reply = client.post(f"/api/{path}", json=json)
            assert reply.status_code == 422
            assert text in reply.json()["detail"]
    reply = client.post("/api/ideas", json=body() | {"return_by": "00:30"})
    assert reply.json()["detail"] == "Wander plans days that end before midnight."
    reply = client.post("/api/ideas", json=body() | {"budget_cents": "much"})
    assert reply.json()["detail"] == "Please check your entries."


def test_reply_says_where_the_time_went(client: TestClient) -> None:
    reply = client.post("/api/trips", json={"request": body(), "destination_id": "town"})
    parts = dict(part.split(";dur=") for part in reply.headers["Server-Timing"].split(", "))
    assert 0 < float(parts["solver"]) < float(parts["total"])


def test_demo_mode_is_labelled_and_needs_no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(*_: Any, **__: Any) -> None:
        raise AssertionError("demo mode asked the network")

    monkeypatch.setattr(httpx.AsyncClient, "send", no_network)
    app = create_app(settings=Settings(database_url="", demo=True), clock=two_days_before)
    with TestClient(app) as browser:
        assert browser.get("/api/health").json()["demo"] is True
        (origin,) = browser.get("/api/stops", params={"q": "bochum"}).json()
        ideas = browser.post("/api/ideas", json=body(origin=origin)).json()["ideas"]
        assert "invented" in ideas[0]["weather"]["source"]
        for idea in ideas[:5]:
            choice = {"request": body(origin=origin), "destination_id": idea["destination"]["id"]}
            trip = browser.post("/api/trips", json=choice).json()["trip"]
            for ride in (trip["outbound"], trip["homebound"]):
                assert "Invented" in ride["source"]
                assert all("Demo" in leg["line"] for leg in ride["legs"] if leg["line"])


def test_a_dead_database_only_switches_saving_off() -> None:
    settings = Settings(database_url="postgresql://nobody@127.0.0.1:1/none")
    app = create_app(
        destinations=[town()], gateway=Railway(), weather=offline_weather(), settings=settings
    )
    with TestClient(app) as browser:
        assert browser.get("/api/health").json()["saving"] is False


def test_a_database_that_dies_later_is_explained() -> None:
    store = PostgresStore("postgresql://nobody@127.0.0.1:1/none")
    app = create_app(
        destinations=[town()], gateway=Railway(), weather=offline_weather(), store=store,
        settings=Settings(database_url=""),
    )  # fmt: skip
    with TestClient(app) as browser:
        reply = browser.get("/api/adventures/abc")
        assert reply.status_code == 503
        assert "try again" in reply.json()["detail"]


def test_the_contact_reaches_the_transport_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: a contact in .env was ignored without a word."""
    seen: list[str] = []
    real = TransitClient

    def spy(provider: str, *, settings: TransitSettings) -> TransitClient:
        seen.append(settings.contact)
        return real(provider, settings=settings)

    monkeypatch.setattr("wander.api.TransitClient", spy)
    settings = Settings(database_url="", contact="https://example.org")
    with TestClient(
        create_app(destinations=[town()], weather=offline_weather(), settings=settings)
    ):
        assert seen == ["https://example.org"]


def test_surprise_avoids_what_was_seen(client: TestClient) -> None:
    reply = client.post("/api/surprise", json={"request": body(), "exclude": ["town"]})
    assert reply.json()["destination"]["id"] == "other"
    reply = client.post("/api/surprise", json={"request": body(), "exclude": ["town", "other"]})
    assert reply.status_code == 409


def test_errors_are_readable(client: TestClient, railway: Railway) -> None:
    choice = {"request": body(budget_cents=0), "destination_id": "town"}
    reply = client.post("/api/trips", json=choice)
    assert reply.status_code == 409
    assert "budget" in reply.json()["detail"]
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
    assert client.get("/api/health").json() == {
        "status": "ok",
        "destinations": 2,
        "saving": True,
        "demo": False,
    }
    assert len(client.get("/api/destinations").json()) == 2


def test_everything_but_saving_works_without_a_database() -> None:
    app = create_app(
        destinations=[town()], gateway=Railway(), weather=offline_weather(),
        settings=Settings(database_url=""), clock=two_days_before,
    )  # fmt: skip
    with TestClient(app) as browser:
        assert browser.get("/api/health").json()["saving"] is False
        reply = browser.post("/api/adventures", json={"plan_id": "any"})
        assert reply.status_code == 503
