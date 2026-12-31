"""Stable JSON text for model and claim activity records."""

import json
from typing import Any


def as_json(value: Any) -> str:
    """Encode JSON with readable Unicode and deterministic spacing."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
