"""The reference scenario: a student in Bochum, a free Saturday, a Deutschlandticket and €25.

Run from ``backend``:  uv run python ../examples/bochum_saturday.py [destination-id]

Ideas come from the local catalogue. Live connections are requested for one destination only.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date, time, timedelta

import httpx
from transitcore import Settings as TransitSettings
from transitcore import TransitClient

from wander.catalogue import Interest, load
from wander.config import Settings
from wander.ideas import euros, suggest
from wander.planner import NoTrip, plan_trip
from wander.requests import Origin, TripRequest
from wander.transit import Ride, VrrGateway
from wander.weather import WeatherService


def next_saturday() -> date:
    today = date.today()
    return today + timedelta(days=(5 - today.weekday()) % 7 or 7)


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    places = load()
    async with (
        TransitClient("vrr", settings=TransitSettings(contact=Settings().contact)) as transit,
        httpx.AsyncClient() as web,
    ):
        gateway = VrrGateway(transit)
        origin: Origin = (await gateway.stops("Bochum Hbf"))[0]
        request = TripRequest(
            origin=origin, day=next_saturday(), depart=time(8), return_by=time(21),
            budget_cents=2500, student=True,
            interests=frozenset({Interest.HISTORY, Interest.ART, Interest.ARCHITECTURE}),
        )  # fmt: skip
        forecasts = await WeatherService(web).forecast(
            request.day, [(p.lat, p.lon) for p in places]
        )
        ideas = suggest(places, request, forecasts)
        print(f"{request.day:%A %d %B %Y}, from {origin.name}.")
        print(f"{len(ideas)} of {len(places)} places fit:")
        for idea in ideas:
            name, minutes = idea.destination.name, idea.travel_minutes_estimate
            print(f"  {idea.score:3} {name}, about {minutes} min")
        wanted = sys.argv[1] if len(sys.argv) > 1 else ideas[0].destination.id
        chosen = next(idea for idea in ideas if idea.destination.id == wanted)
        try:
            trip = await plan_trip(chosen.destination, request, chosen.weather, gateway)
        except NoTrip as problem:
            print(f"\n{chosen.destination.name}: {problem}")
            return

    print(f"\n{trip.destination.name}: {trip.destination.tagline}")
    print(f"Why: {'; '.join(chosen.reasons)}")
    show(trip.outbound)
    for stay in trip.stays:
        print(
            f"  {stay.start:%H:%M}-{stay.end:%H:%M} {stay.attraction.name}, "
            f"{euros(stay.cost_cents)} (walk {stay.walk_minutes} min, "
            f"free time before {stay.wait_minutes} min). {stay.why}"
        )
    show(trip.homebound)
    last = trip.last_chance
    print(f"Latest way home: {last.depart:%H:%M}, arriving {last.arrive:%H:%M}")
    print(f"Costs: {euros(trip.costs.admissions_cents)} admissions. {trip.costs.transport_note}")
    print(f"Times in minutes: {trip.times}")
    texts = {"Reasons": trip.reasons, "Note": trip.warnings, "Left out": trip.left_out}
    for title, lines in texts.items():
        for line in lines:
            print(f"{title}: {line}")
    print(f"Sources: {trip.outbound.source}; opening times and prices: see the catalogue")


def show(ride: Ride) -> None:
    print(f"  {ride.depart:%H:%M}-{ride.arrive:%H:%M}, ticket: {ride.ticket}")
    for leg in ride.legs:
        name = f"{leg.line} to {leg.end_name}" if leg.line else f"walk to {leg.end_name}"
        print(f"      {leg.depart:%H:%M}-{leg.arrive:%H:%M} {name}{' (live)' if leg.live else ''}")


if __name__ == "__main__":
    asyncio.run(main())
