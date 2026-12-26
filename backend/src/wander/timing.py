"""Shows in each reply where the time went, as a standard ``Server-Timing`` header.

Browsers display it in their developer tools. The latency benchmark reads it, so that waiting
for the timetable and solving are measured apart.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_spans: ContextVar[dict[str, float] | None] = ContextVar("spans", default=None)


@contextmanager
def span(name: str) -> Iterator[None]:
    """Adds the time spent inside to the current request, if there is one."""
    started = time.perf_counter()
    try:
        yield
    finally:
        spans = _spans.get()
        if spans is not None:
            spans[name] = spans.get(name, 0) + time.perf_counter() - started


@contextmanager
def collect() -> Iterator[dict[str, float]]:
    spans: dict[str, float] = {}
    token = _spans.set(spans)
    try:
        with span("total"):
            yield spans
    finally:
        _spans.reset(token)


def header(spans: dict[str, float]) -> str:
    return ", ".join(f"{name};dur={1000 * seconds:.1f}" for name, seconds in spans.items())
