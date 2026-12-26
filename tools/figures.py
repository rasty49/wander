"""Draws the figures of the documentation from real optimiser output and docs/benchmark.json.

Run from ``backend``:  uv run python ../tools/figures.py
"""

from __future__ import annotations

import json
import math

from benchmark import ROOT, greedy

from wander.optimizer import Attraction, Plan, Problem, optimize

INK, SOFT, EDGE, PAPER = "#12241f", "#4c5f59", "#d5e2de", "#fbfdfc"
VISIT, OPEN, OTHER, WAIT = "#00806a", "#cfe3dd", "#c4570a", "#9fb3ad"
FONT = "font-family=\"system-ui, 'Segoe UI', sans-serif\""


def text(x: float, y: float, words: str, *, size: int = 15, fill: str = INK, more: str = "") -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" {more}>{words}</text>'


def bar(x: float, y: float, width: float, height: float, fill: str, radius: int = 4) -> str:
    size = f'x="{x:.1f}" y="{y:.1f}" width="{max(width, 1.5):.1f}" height="{height}"'
    return f'<rect {size} rx="{min(radius, width / 2):.1f}" fill="{fill}"/>'


def save(name: str, width: int, height: int, title: str, parts: list[str]) -> None:
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" {FONT}>'
    )
    body = "\n".join([head, f"<title>{title}</title>", bar(0, 0, width, height, PAPER, 12), *parts])
    path = ROOT / "docs" / "images" / name
    path.write_text(body + "\n</svg>\n", encoding="utf-8", newline="\n")


def example() -> Problem:
    """An invented town. The best single place takes the whole morning."""
    places = [
        ("Castle", 150, 150, 0, [(630, 810)]),
        ("Art museum", 110, 75, 700, [(600, 720)]),
        ("Market hall", 70, 45, 0, [(600, 780)]),
        ("Cathedral", 80, 40, 0, [(600, 705), (840, 990)]),
        ("Tower", 90, 40, 500, [(780, 990)]),
        ("Mine tour", 120, 90, 1200, [(810, 990)]),
    ]
    spots = [(0, 0), (19, 4), (5, 5), (8, 1), (10, 6), (13, 9), (7, 12)]
    walking = tuple(tuple(round(math.dist(a, b)) for b in spots) for a in spots)
    return Problem(
        attractions=tuple(
            Attraction(id=n, score=s, visit_minutes=v, cost_cents=c, opening=tuple(o))
            for n, s, v, c, o in places
        ),
        walking=walking, start=600, end=975, budget_cents=2000, max_walking=75,
    )  # fmt: skip


def timeline(problem: Problem, plan: Plan, top: float, title: str, note: str) -> list[str]:
    left, scale, row = 200, 1.65, 34

    def x(minute: float) -> float:
        return left + (minute - 600) * scale

    parts = [
        text(24, top, title, size=20, more='font-weight="700"'),
        text(24, top + 23, note, fill=SOFT),
    ]
    top += 62
    rows = {place.id: top + i * row for i, place in enumerate(problem.attractions)}
    bottom = top + len(rows) * row
    for minute in range(600, 1000, 60):
        line = f'<path d="M{x(minute):.1f} {top - 8}V{bottom}" stroke="{EDGE}"/>'
        parts += [
            line,
            text(
                x(minute),
                top - 14,
                f"{minute // 60}:00",
                size=13,
                fill=SOFT,
                more='text-anchor="middle"',
            ),
        ]
    visits = {visit.attraction_id: visit for visit in plan.visits}
    for place in problem.attractions:
        y, seen = rows[place.id], place.id in visits
        weight = 'font-weight="600"' if seen else ""
        parts.append(
            text(24, y + 17, f"{place.id}, {place.score}", fill=INK if seen else SOFT, more=weight)
        )
        parts += [bar(x(o), y + 2, (min(c, 1000) - o) * scale, 22, OPEN) for o, c in place.opening]
    way = [(x(problem.start), top - 4.0)]
    for visit in plan.visits:
        y = rows[visit.attraction_id] + 13
        way += [(x(visit.start), y), (x(visit.end), y)]
    way.append((x(plan.back_at_station), bottom + 4.0))
    line = " ".join(f"{a:.1f},{b:.1f}" for a, b in way)
    parts.append(f'<polyline points="{line}" fill="none" stroke="{INK}" stroke-width="2"/>')
    for a, b in (way[0], way[-1]):
        parts.append(
            f'<circle cx="{a:.1f}" cy="{b:.1f}" r="5" fill="{PAPER}" stroke="{INK}" stroke-width="3"/>'
        )
    for visit in plan.visits:
        y = rows[visit.attraction_id]
        parts.append(bar(x(visit.start), y + 2, (visit.end - visit.start) * scale, 22, VISIT))
    end = 'font-weight="600" text-anchor="end"'
    parts.append(
        text(
            x(plan.back_at_station) - 12,
            bottom + 10,
            "back at the station",
            size=13,
            fill=SOFT,
            more=end,
        )
    )
    return parts


def optimizer() -> None:
    problem = example()
    simple, best = greedy(problem), optimize(problem)

    def note(plan: Plan) -> str:
        return (
            f"{len(plan.visits)} visits. Score {plan.objective + plan.walking_minutes} minus "
            f"{plan.walking_minutes} minutes of walking = {plan.objective}."
        )

    legend = [
        bar(24, 26, 26, 16, OPEN), text(58, 40, "open", size=14),
        bar(112, 26, 26, 16, VISIT), text(146, 40, "visit", size=14),
        f'<path d="M200 34H226" stroke="{INK}" stroke-width="2"/>', text(234, 40, "walk or wait", size=14),
        text(836, 40, "Invented example. The number is the score.", size=14, fill=SOFT, more='text-anchor="end"'),
    ]  # fmt: skip
    save(
        "optimizer.svg", 860, 700, "The same day planned greedily and exactly",
        legend
        + timeline(problem, simple, 84, "Best place first", note(simple))
        + timeline(problem, best, 396, "Exact optimiser", note(best)),
    )  # fmt: skip
    print("greedy", simple.objective, [v.attraction_id for v in simple.visits])
    print("exact", best.objective, [v.attraction_id for v in best.visits])


def benchmark() -> None:
    data = json.loads((ROOT / "docs" / "benchmark.json").read_text(encoding="utf-8"))
    parts = [text(24, 36, "The optimiser alone", size=20, more='font-weight="700"')]
    parts.append(
        text(24, 59, "Median of 20 random problems (every order: 3). Log scale.", fill=SOFT)
    )

    def x(places: int) -> float:
        return 84 + (places - 4) / 21 * 270

    def y(value: float) -> float:
        return 320 - (math.log10(value) + 4) / 4.5 * 220

    for value, label in (
        (0.0001, "0.1 ms"),
        (0.001, "1 ms"),
        (0.01, "10 ms"),
        (0.1, "0.1 s"),
        (1, "1 s"),
    ):
        parts.append(f'<path d="M78 {y(value):.1f}H366" stroke="{EDGE}"/>')
        parts.append(text(70, y(value) + 5, label, size=13, fill=SOFT, more='text-anchor="end"'))
    sizes = data["optimiser"]["sizes"]
    for key, colour in (("brute_force_median_s", OTHER), ("median_s", VISIT)):
        points = [(x(row["places"]), y(row[key])) for row in sizes if key in row]
        line = " ".join(f"{a:.1f},{b:.1f}" for a, b in points)
        parts.append(f'<polyline points="{line}" fill="none" stroke="{colour}" stroke-width="2"/>')
        parts += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="5" fill="{colour}"/>' for a, b in points]
    parts += [text(148, y(0.9), "try every order", size=14), text(226, y(0.035), "CP-SAT", size=14)]
    for row in sizes:
        parts.append(
            text(
                x(row["places"]),
                342,
                str(row["places"]),
                size=13,
                fill=SOFT,
                more='text-anchor="middle"',
            )
        )
    parts.append(
        text(219, 364, "places to choose from", size=13, fill=SOFT, more='text-anchor="middle"')
    )

    left, scale = 560, 260 / 1800
    parts.append(text(420, 36, "A complete request", size=20, more='font-weight="700"'))
    pretended = max(row["pretended_delay_ms"] for row in data["requests"]) / 1000
    parts.append(
        text(420, 59, f"Median. Each timetable question is set to take {pretended:g} s.", fill=SOFT)
    )
    for i, (name, colour) in enumerate(
        (("timetable", WAIT), ("optimiser", VISIT), ("everything else", OTHER))
    ):
        parts += [bar(420 + i * 110, 78, 14, 14, colour, 3), text(440 + i * 110, 90, name, size=14)]
    shown = [r for r in data["requests"] if r["request"] == "ideas" or r["pretended_delay_ms"]]
    for i, row in enumerate(shown):
        top = 120 + i * 54
        who = "1 traveller" if row["travellers"] == 1 else f"{row['travellers']} at once"
        parts.append(
            text(
                420,
                top + 16,
                "Ideas" if row["request"] == "ideas" else "Trip",
                more='font-weight="600"',
            )
        )
        parts.append(text(420, top + 34, who, size=13, fill=SOFT))
        wait, solve = row["median_waiting_for_timetable_ms"], row["median_optimiser_ms"]
        position = float(left)
        for value, colour in (
            (wait, WAIT),
            (solve, VISIT),
            (row["median_ms"] - wait - solve, OTHER),
        ):
            if value > 0.5:
                parts.append(bar(position, top + 4, value * scale - 2, 24, colour, 3))
                position += max(value * scale, 3.5)
        total = row["median_ms"]
        parts.append(
            text(
                position + 6,
                top + 22,
                f"{total / 1000:.1f} s" if total > 999 else f"{total:.0f} ms",
                size=14,
            )
        )
    save("benchmark.svg", 900, 384, "Optimiser time and complete request time", parts)


if __name__ == "__main__":
    optimizer()
    benchmark()
