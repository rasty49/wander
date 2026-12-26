from __future__ import annotations

import time

from wander.timing import collect, header, span


def test_repeated_parts_add_up() -> None:
    with span("outside"):
        pass  # without a request, nothing is recorded
    with collect() as spans:
        for _ in range(3):
            with span("transit"):
                time.sleep(0.01)
    assert set(spans) == {"transit", "total"}
    assert spans["transit"] >= 0.03
    assert spans["total"] >= spans["transit"]
    assert header({"solver": 0.0123}) == "solver;dur=12.3"
