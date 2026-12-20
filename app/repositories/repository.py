"""Persistence repository helpers; SQL stays outside HTTP handlers."""
from __future__ import annotations

import json
from typing import Any


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def row_to_dict(row: Any) -> dict[str, Any] | None:
    return dict(row) if row is not None else None
