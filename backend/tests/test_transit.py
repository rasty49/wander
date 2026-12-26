from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, cast

import pytest
from transitcore import TransitClient, TransitError
from transitcore.models import (
    EventTime,
    GeoPoint,
    Journey,
    Leg,
    Line,
    Provenance,
    Stop,
    StopCall,
    TicketStatus,
    TicketVerdict,
    TransportMode,
)

from tests.fakes import HOME, at
from wander.transit import TransitUnavailable, VrrGateway, to_ride


def leg(line: str | None, depart: str, arrive: str, **times: Any) -> Leg:
    """SYNTHETIC journey parts."""
    return Leg(
        line=Line(name=line, mode=TransportMode.REGIONAL_RAIL) if line else None,
        origin=StopCall(
            stop=Stop(id="1", name="A", provider="x"),
            departure=EventTime(planned=at(depart), **times),
        ),
        destination=StopCall(
            stop=Stop(id="2", name="B", provider="x"), arrival=EventTime(planned=at(arrive))
        ),
        duration=at(arrive) - at(depart),
    )


def journey(*legs: Leg, status: TicketStatus = TicketStatus.ELIGIBLE) -> Journey:
    return Journey(
        legs=legs,
        deutschlandticket=TicketVerdict(status=status, reason="test"),
        provenance=Provenance(
            provider="x",
            observed_at=at("07:00"),
            attribution="Test data",
            source_url="",
            terms_url="",
        ),
    )


class Client:
    """Stands in for TransitCore and records the questions."""

    def __init__(self, *answers: list[Journey]) -> None:
        self.answers, self.calls = list(answers), list[dict[str, Any]]()
        self.error: TransitError | None = None

    async def journeys(self, start: object, end: object, **values: Any) -> list[Journey]:
        if self.error:
            raise self.error
        self.calls.append({"start": start, "end": end} | values)
        return self.answers.pop(0)

    async def search_stations(self, query: str, *, limit: int) -> list[Stop]:
        if self.error:
            raise self.error
        return [
            Stop(id="1", name=query, provider="x", location=GeoPoint(lat=51, lon=7)),
            Stop(id="2", name="No place", provider="x"),
            Stop(id="3", name="Amsterdam", provider="x", location=GeoPoint(lat=52.38, lon=4.9)),
        ]


def gateway(client: Client) -> VrrGateway:
    return VrrGateway(cast(TransitClient, client))


def test_ride_keeps_plan_and_live_data_apart() -> None:
    late = at("08:05")
    ride = to_ride(
        journey(
            leg("RE1", "08:00", "08:30", predicted=late),
            leg(None, "08:30", "08:36"),
            leg("107", "08:40", "09:00"),
        )
    )
    assert ride is not None
    first, walk, second = ride.legs
    assert (first.depart, first.live, first.delay_minutes) == (late, True, 5)
    assert (walk.kind, walk.live) == ("walk", False)
    assert (second.live, second.delay_minutes) == (False, None)
    assert ride.shortest_change_minutes == 4  # ten minutes, six of them walking
    assert ride.minutes == 55
    assert ride.transfers == 1


async def test_asks_for_covered_connections_first() -> None:
    good = journey(leg("RE1", "08:00", "08:30"))
    client = Client([good, good])
    rides = await gateway(client).rides(HOME, (51.5, 7.1), when=at("08:00"))
    assert len(rides) == 1  # the double is gone
    assert client.calls[0]["start"] == HOME.stop_id
    assert client.calls[0]["end"] == GeoPoint(lat=51.5, lon=7.1)
    assert client.calls[0]["deutschlandticket_only"] is True


async def test_falls_back_with_an_honest_verdict() -> None:
    client = Client([], [journey(leg("X1", "08:00", "08:30"), status=TicketStatus.UNKNOWN)])
    rides = await gateway(client).rides(HOME, (51.5, 7.1), when=at("08:00"))
    assert [ride.ticket for ride in rides] == ["unknown"]
    assert [call["deutschlandticket_only"] for call in client.calls] == [True, False]


async def test_cancelled_broken_and_incomplete_journeys_are_dropped() -> None:
    cancelled = journey(leg("RE1", "08:00", "08:30", cancelled=True))
    missed = journey(leg("RE1", "08:00", "08:30"), leg("RE2", "08:29", "09:00"))
    base = leg("RE1", "08:00", "08:30")
    incomplete = journey(
        base.model_copy(update={"destination": StopCall(stop=base.destination.stop)})
    )
    client = Client([cancelled, missed, incomplete], [])
    assert await gateway(client).rides(HOME, HOME, when=at("08:00")) == []


async def test_provider_failure_is_not_an_empty_result() -> None:
    client = Client()
    client.error = TransitError("down")
    with pytest.raises(TransitUnavailable):
        await gateway(client).rides(HOME, HOME, when=datetime.now().astimezone() + timedelta(1))
    with pytest.raises(TransitUnavailable):
        await gateway(client).stops("Bochum")


async def test_unusable_stops_do_not_hide_the_others() -> None:
    assert [stop.stop_id for stop in await gateway(Client()).stops("Bochum")] == ["1"]
