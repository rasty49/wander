"""HTTP interface for the web app. Interactive documentation is at ``/docs``."""

from __future__ import annotations

import logging
import secrets
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime, timedelta
from importlib.metadata import version
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from transitcore import Settings as TransitSettings
from transitcore import TransitClient

from wander.catalogue import TRUST, Destination, load
from wander.config import Settings
from wander.demo import DemoGateway, DemoWeather
from wander.geo import BERLIN
from wander.ideas import Idea, suggest, surprise
from wander.planner import NoTrip, Trip, plan_trip
from wander.requests import Origin, TripRequest
from wander.store import (
    Adventure,
    AdventureStore,
    MemoryStore,
    PostgresStore,
    StoreUnavailable,
)
from wander.timing import collect, header
from wander.transit import TransitGateway, TransitUnavailable, VrrGateway
from wander.weather import WeatherService

MAX_PLANNED = 500
"""Plans that can still be saved. Older ones are forgotten first."""
log = logging.getLogger("wander")


class Ideas(BaseModel):
    ideas: list[Idea]
    considered: int
    """Size of the catalogue. The rest does not fit the request."""


class SurpriseRequest(BaseModel):
    request: TripRequest
    exclude: frozenset[str] = Field(default=frozenset(), max_length=200)
    seed: int | None = None
    """Set it to repeat a surprise. Left out, every call is new."""


class TripChoice(BaseModel):
    request: TripRequest
    destination_id: str


class PlannedTrip(BaseModel):
    plan_id: str
    """Send it to save this trip. Only trips planned here can be saved."""
    trip: Trip


class NewAdventure(BaseModel):
    plan_id: str = Field(max_length=60)


class Health(BaseModel):
    status: str = "ok"
    destinations: int
    saving: bool
    demo: bool
    """True if connections and weather are invented."""


def create_app(
    *,
    destinations: Sequence[Destination] | None = None,
    gateway: TransitGateway | None = None,
    weather: WeatherService | DemoWeather | None = None,
    store: AdventureStore | None = None,
    settings: Settings | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(BERLIN),
) -> FastAPI:
    """Pass your own parts to test without network or database."""
    settings = settings or Settings()
    if settings.demo:
        gateway = gateway or DemoGateway(delay_seconds=settings.demo_delay_seconds)
        weather = weather or DemoWeather()
        if store is None and not settings.database_url:
            store = MemoryStore()
    planned: OrderedDict[str, tuple[TripRequest, Trip]] = OrderedDict()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            places = tuple(destinations) if destinations is not None else load()
            app.state.places = {place.id: place for place in places}
            app.state.gateway = gateway or VrrGateway(
                await stack.enter_async_context(
                    TransitClient("vrr", settings=TransitSettings(contact=settings.contact))
                )
            )
            app.state.weather = weather or WeatherService(
                await stack.enter_async_context(httpx.AsyncClient())
            )
            app.state.store = store
            if store is None and settings.database_url:
                database = PostgresStore(settings.database_url)
                try:
                    await database.prepare()
                    app.state.store = database
                except StoreUnavailable:
                    log.warning("The database does not answer. Saving is switched off.")
            yield

    app = FastAPI(title="Wander", version=version("wander"), lifespan=lifespan)

    @app.exception_handler(NoTrip)
    async def no_trip(_: Request, error: NoTrip) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(TransitUnavailable)
    async def no_transit(_: Request, error: TransitUnavailable) -> JSONResponse:
        text = "The timetable service does not answer right now. Please try again in a moment."
        return JSONResponse({"detail": text}, status_code=503)

    @app.exception_handler(StoreUnavailable)
    async def no_store(_: Request, error: StoreUnavailable) -> JSONResponse:
        text = "Saved days can't be reached right now. Please try again in a moment."
        return JSONResponse({"detail": text}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        """Our own rules are written for travellers. Technical messages are not."""
        own = [e["msg"] for e in error.errors() if e["type"] == "value_error"]
        text = own[0].removeprefix("Value error, ") if own else "Please check your entries."
        return JSONResponse({"detail": text}, status_code=422)

    @app.middleware("http")
    async def timing(
        request: Request, answer: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        with collect() as spans:
            response = await answer(request)
        response.headers["Server-Timing"] = header(spans)
        return response

    def check_day(request: TripRequest) -> None:
        now = clock()
        if request.earliest_departure < now - timedelta(minutes=5):
            raise HTTPException(422, "This start time has passed. Please choose a later one.")
        if request.day > now.date() + TRUST:
            raise HTTPException(422, "Opening times are not known that far ahead.")

    @app.get("/api/health")
    async def health() -> Health:
        return Health(
            destinations=len(app.state.places),
            saving=app.state.store is not None,
            demo=settings.demo,
        )

    @app.get("/api/destinations")
    async def catalogue() -> list[Destination]:
        return list(app.state.places.values())

    @app.get("/api/stops")
    async def stops(q: Annotated[str, Query(min_length=3, max_length=80)]) -> list[Origin]:
        found: list[Origin] = await app.state.gateway.stops(q)
        return found

    async def ranked(request: TripRequest) -> list[Idea]:
        check_day(request)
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
    async def trips(choice: TripChoice) -> PlannedTrip:
        """A complete day with live connections, for one destination the traveller chose."""
        check_day(choice.request)
        place = app.state.places.get(choice.destination_id)
        if place is None:
            raise HTTPException(404, "Unknown destination")
        # The same forecast as in the ideas, so it usually comes from memory.
        places = list(app.state.places.values())
        forecasts = await app.state.weather.forecast(
            choice.request.day, [(p.lat, p.lon) for p in places]
        )
        forecast = forecasts[places.index(place)]
        trip = await plan_trip(place, choice.request, forecast, app.state.gateway)
        plan_id = secrets.token_urlsafe(16)
        planned[plan_id] = (choice.request, trip)
        if len(planned) > MAX_PLANNED:
            planned.popitem(last=False)
        return PlannedTrip(plan_id=plan_id, trip=trip)

    def database() -> AdventureStore:
        if app.state.store is None:
            raise HTTPException(503, "Saving is switched off, because no database is configured.")
        store: AdventureStore = app.state.store
        return store

    @app.post("/api/adventures", status_code=201)
    async def save(adventure: NewAdventure) -> Adventure:
        store = database()
        if adventure.plan_id not in planned:
            raise HTTPException(410, "This plan is too old to save. Please plan the day again.")
        return await store.save(*planned[adventure.plan_id])

    @app.get("/api/adventures/{adventure_id}")
    async def saved(adventure_id: str) -> Adventure:
        return _found(await database().get(adventure_id))

    @app.post("/api/adventures/{adventure_id}/completed")
    async def completed(adventure_id: str) -> Adventure:
        return _found(await database().complete(adventure_id))

    @app.delete("/api/adventures/{adventure_id}", status_code=204)
    async def delete(adventure_id: str) -> None:
        if not await database().delete(adventure_id):
            raise HTTPException(404, "This adventure does not exist")

    return app


def _found(adventure: Adventure | None) -> Adventure:
    if adventure is None:
        raise HTTPException(404, "This adventure does not exist")
    return adventure
