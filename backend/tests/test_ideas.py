from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from tests.fakes import SATURDAY, attraction, hours, town, trip_request
from wander.catalogue import Destination, OpenState
from wander.ideas import Idea, options_on, suggest, surprise
from wander.weather import Weather

RAIN = Weather(available=True, label="Rain", rain_mm=8, rain_probability=90)


def rate(place: Destination, weather: Weather | None = None, **values: Any) -> Idea | None:
    found = suggest([place], trip_request(**values), [weather or Weather()])
    return found[0] if found else None


def test_idea_explains_itself() -> None:
    idea = rate(town(), interests=["history"])
    assert idea is not None
    assert "Matches your interest in history" in idea.reasons
    assert "Open on Saturday: Museum" in idea.reasons
    assert any("€6" in reason for reason in idea.reasons)


@pytest.mark.parametrize(
    ("place", "values"),
    [
        (town(attraction("museum", opening=hours("10:00", "17:00", closed_on=["01-02"]))), {}),
        (town(attraction("museum", opening={"status": "unknown"})), {}),
        (town(attraction("museum", price={"status": "unknown"})), {}),
        (town(), {"budget_cents": 599}),
        (town(), {"interests": ["nature"]}),
        (town(), {"depart": "17:00", "return_by": "22:00"}),  # closed on arrival
        (town(lat=50.4, lon=6.0), {"depart": "10:00", "return_by": "15:00"}),  # too far
    ],
)
def test_place_that_cannot_work_is_not_suggested(
    place: Destination, values: dict[str, Any]
) -> None:
    assert rate(place, **values) is None


def test_unconfirmed_facts_are_named() -> None:
    place = town(
        attraction("museum"),
        attraction("tower", opening={"status": "unknown"}),
        attraction("garden", price={"status": "unknown"}),
        attraction("palace", price={"status": "paid", "adult_cents": 9900}),
        attraction("chapel", opening=hours("10:00", "17:00", closed_on=["01-02"])),
    )
    idea = rate(place)
    assert idea is not None
    text = " / ".join(idea.cautions)
    assert "Opening times of Tower are not confirmed" in text
    assert "The price of Garden is not confirmed" in text
    assert "Palace costs more" in text
    assert "Chapel is closed" in text


def test_student_price_only_for_students_and_only_if_known() -> None:
    place = town().attractions[0]
    assert place.cost_on(SATURDAY, student=True) == 600
    assert place.cost_on(SATURDAY, student=False) == 1000
    without = town(attraction("a", price={"status": "paid", "adult_cents": 700})).attractions[0]
    assert without.cost_on(SATURDAY, student=True) == 700


def test_rain_prefers_indoors() -> None:
    inside = town()
    outside = town(attraction("park", indoor=False))
    dry = suggest([inside, outside], trip_request(), [Weather()] * 2)
    wet = suggest([inside, outside], trip_request(), [RAIN] * 2)
    assert dry[0].score == dry[1].score
    assert wet[0].score > wet[1].score
    assert wet[0].destination == inside


def test_views_and_nature_need_daylight() -> None:
    hill = attraction("hill", indoor=False, interests=["views"], opening={"status": "always"})
    street = attraction("street", indoor=False, opening={"status": "always"})
    winter = options_on(town(hill, street), trip_request(), Weather())
    assert winter[0].periods[0][1] < 17 * 60  # the sun sets at about 16:35
    assert winter[1].periods[0][1] == 22 * 60
    summer = options_on(town(hill), trip_request(day=date(2027, 6, 19)), Weather())
    assert summer[0].periods[0][1] > 21 * 60


def test_last_admission_shortens_the_window() -> None:
    place = attraction("cave", opening=hours("10:00", "17:00", last_admission_minutes=90))
    option = options_on(town(place), trip_request(), Weather())[0]
    # Latest start is 15:30, so a visit of 60 minutes ends by 16:30.
    assert option.periods == ((600, 990),)
    assert option.state is OpenState.OPEN


def test_surprise_is_repeatable_varied_and_respects_exclusions() -> None:
    places = [town(attraction(f"m{i}"), id=f"town-{i}") for i in range(10)]
    ideas = suggest(places, trip_request(), [Weather()] * 10)
    picks = {surprise(ideas, seed=seed).destination.id for seed in range(40)}
    assert len(picks) >= 3
    assert surprise(ideas, seed=5) == surprise(ideas, seed=5)
    left = frozenset(f"town-{i}" for i in range(9))
    assert surprise(ideas, seed=1, exclude=left).destination.id == "town-9"
    with pytest.raises(LookupError):
        surprise(ideas, seed=1, exclude=left | {"town-9"})


def test_trip_needs_three_hours() -> None:
    with pytest.raises(ValueError, match="three hours"):
        trip_request(depart="10:00", return_by="12:00")


def test_daylight_does_not_matter_indoors() -> None:
    tower = attraction("tower", interests=["views"], opening={"status": "always"})
    assert options_on(town(tower), trip_request(), Weather())[0].periods[0][1] == 22 * 60


def test_near_places_and_matching_visits_score_higher() -> None:
    near, far = town(), town(attraction("museum", lon=6.60), id="far", lon=6.60)
    ideas = suggest([far, near], trip_request(), [Weather()] * 2)
    assert [idea.destination.id for idea in ideas] == ["town", "far"]
    place = town(attraction("a", interests=["art"]), attraction("b", interests=["history"]))
    art, history = options_on(place, trip_request(interests=["art"]), Weather())
    assert art.score > history.score


def test_better_places_are_drawn_more_often() -> None:
    good = town(attraction("a", interests=["art"]))
    weak = [
        town(
            attraction(f"m{i}", interests=["art"], visit_minutes=15, lon=6.70),
            id=f"weak-{i}", lon=6.70,
        )
        for i in range(5)
    ]  # fmt: skip
    ideas = suggest([*weak, good], trip_request(interests=["art"]), [Weather()] * 6)
    assert len(ideas) == 6
    picks = [surprise(ideas, seed=seed).destination.id for seed in range(300)]
    counts = {name: picks.count(name) for name in set(picks)}
    assert max(counts, key=lambda name: counts[name]) == "town"
    assert len(counts) == 3, "only the better half is drawn"


def test_far_walks_are_not_promised() -> None:
    """Regression: ideas named places that the plan then left out."""
    place = town(attraction("near"), attraction("ruin", lat=51.515))  # 29 minutes each way
    easy, active = rate(place, activity="easy"), rate(place, activity="active")
    assert easy is not None
    assert active is not None
    assert (easy.things_to_do, active.things_to_do) == (1, 2)
    assert "Ruin is a longer walk than you want" in easy.cautions
    assert not any("Ruin" in reason for reason in easy.reasons)


def test_things_to_do_counts_only_what_you_can_afford() -> None:
    place = town(attraction("dear"), attraction("free", price={"status": "free"}))
    idea = rate(place, budget_cents=0)
    assert idea is not None
    assert idea.things_to_do == 1


@pytest.mark.parametrize(("depart", "back"), [("20:00", "00:30"), ("10:00", "10:00")])
def test_days_end_before_midnight(depart: str, back: str) -> None:
    with pytest.raises(ValueError, match="before midnight"):
        trip_request(depart=depart, return_by=back)
