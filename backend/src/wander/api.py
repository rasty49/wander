"""HTTP interface for the web app. Interactive documentation is at ``/docs``."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from transitcore import TransitClient

from wander.catalogue import Destination, load
from wander.config import Settings
from wander.ideas import Idea, suggest, surprise
from wander.planner import NoTrip, Trip, plan_trip
from wander.requests import Origin, TripRequest
from wander.store import Adventure, AdventureStore, PostgresStore
from wander.transit import TransitGateway, TransitUnavailable, VrrGateway
from wander.weather import ATTRIBUTION, WeatherService


class Ideas(BaseModel):
    ideas: list[Idea]
    considered: int
    """Size of the catalogue. The rest does not fit the request."""
    weather_source: str = ATTRIBUTION


class SurpriseRequest(BaseModel):
    request: TripRequest
    exclude: frozenset[str] = Field(default=frozenset(), max_length=200)
    seed: int | None = None
    """Set it to repeat a surprise. Left out, every call is new."""


class TripChoice(BaseModel):
    request: TripRequest
    destination_id: str


class NewAdventure(BaseModel):
    request: TripRequest
    trip: Trip


class Health(BaseModel):
    status: str = "ok"
    destinations: int
    saving: bool


def create_app(
    *,
    destinations: Sequence[Destination] | None = None,
    gateway: TransitGateway | None = None,
    weather: WeatherService | None = None,
    store: AdventureStore | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Pass your own parts to test without network or database."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            places = tuple(destinations) if destinations is not None else load()
            app.state.places = {place.id: place for place in places}
            app.state.gateway = gateway or VrrGateway(
                await stack.enter_async_context(TransitClient())
            )
            app.state.weather = weather or WeatherService(
                await stack.enter_async_context(httpx.AsyncClient())
            )
            app.state.store = store
            if store is None and settings.database_url:
                database = PostgresStore(settings.database_url)
                await database.prepare()
                app.state.store = database
            yield

    app = FastAPI(title="Wander", version="0.1.0", lifespan=lifespan)

    @app.exception_handler(NoTrip)
    async def no_trip(_: Request, error: NoTrip) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(TransitUnavailable)
    async def no_transit(_: Request, error: TransitUnavailable) -> JSONResponse:
        text = "The timetable service does not answer right now. Please try again in a moment."
        return JSONResponse({"detail": text}, status_code=503)

    @app.get("/api/health")
    async def health() -> Health:
        return Health(destinations=len(app.state.places), saving=app.state.store is not None)

    @app.get("/api/destinations")
    async def catalogue() -> list[Destination]:
        return list(app.state.places.values())

    @app.get("/api/stops")
    async def stops(q: Annotated[str, Query(min_length=3, max_length=80)]) -> list[Origin]:
        found: list[Origin] = await app.state.gateway.stops(q)
        return found

    async def ranked(request: TripRequest) -> list[Idea]:
        places = list(app.state.places.values())
        forecasts = await app.state.weather.forecast(request.day, [(p.lat, p.lon) for p in places])
        return suggest(places, request, forecasts)

    @app.post("/api/ideas")
    async def ideas(request: TripRequest) -> Ideas:
        """Ranked from local data only. No live transport request is made."""
        return Ideas(ideas=await ranked(request), considered=len(app.state.places))

    @app.post("/api/surprise")
    async def surprise_me(choice: SurpriseRequest) -> Idea:
        seed = choice.seed if choice.seed is not None else secrets.randbits(32)
        try:
            return surprise(await ranked(choice.request), seed=seed, exclude=choice.exclude)
        except LookupError:
            raise HTTPException(409, "No other place fits this day. Try a wider search.") from None

    @app.post("/api/trips")
    async def trips(choice: TripChoice) -> Trip:
        """A complete day with live connections, for one destination the traveller chose."""
        place = app.state.places.get(choice.destination_id)
        if place is None:
            raise HTTPException(404, "Unknown destination")
        # The same forecast as in the ideas, so it usually comes from memory.
        places = list(app.state.places.values())
        forecasts = await app.state.weather.forecast(
            choice.request.day, [(p.lat, p.lon) for p in places]
        )
        return await plan_trip(
            place, choice.request, forecasts[places.index(place)], app.state.gateway
        )

    def database() -> AdventureStore:
        if app.state.store is None:
            raise HTTPException(503, "Saving is switched off, because no database is configured.")
        store: AdventureStore = app.state.store
        return store

    @app.post("/api/adventures", status_code=201)
    async def save(adventure: NewAdventure) -> Adventure:
        return await database().save(adventure.request, adventure.trip)

    @app.get("/api/adventures/{adventure_id}")
    async def saved(adventure_id: str) -> Adventure:
        return _found(await database().get(adventure_id))

    @app.post("/api/adventures/{adventure_id}/completed")
    async def completed(adventure_id: str) -> Adventure:
        return _found(await database().complete(adventure_id))

    return app


def _found(adventure: Adventure | None) -> Adventure:
    if adventure is None:
        raise HTTPException(404, "This adventure does not exist")
    return adventure
