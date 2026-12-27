"""UnderCover's records in data/, which the backend starts from."""

import json
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent.parent / "data"


def read(name: str) -> Any:
    """Return the parsed JSON file of that name in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


COMPANY = read("company.json")
