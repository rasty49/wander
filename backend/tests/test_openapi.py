from __future__ import annotations

import json
from pathlib import Path

from wander.api import create_app

FILE = Path(__file__).parents[2] / "frontend" / "openapi.json"


def test_frontend_types_match_the_api() -> None:
    """The frontend's types are generated from this file. To update both, run in backend:

    uv run python -m tests.test_openapi, then in frontend: npm run types
    """
    assert json.loads(FILE.read_text(encoding="utf-8")) == create_app().openapi()


if __name__ == "__main__":
    text = json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"
    FILE.write_text(text, encoding="utf-8", newline="\n")
