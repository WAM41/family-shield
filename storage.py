"""Small JSON storage helpers with atomic writes."""

from __future__ import annotations

import json
from pathlib import Path
from threading import RLock
from typing import Any


_LOCK = RLock()


def load_json(path: Path, default: Any) -> Any:
    with _LOCK:
        if not path.exists():
            return default
        try:
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except (json.JSONDecodeError, OSError):
            return default


def save_json(path: Path, value: Any) -> None:
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        temporary.replace(path)
