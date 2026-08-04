"""Bounded activity logging for dashboard actions."""

from __future__ import annotations

from datetime import datetime

from config import ACTIVITY_PATH
from storage import load_json, save_json


MAX_ENTRIES = 100


def load_log() -> list[dict]:
    value = load_json(ACTIVITY_PATH, [])
    return value if isinstance(value, list) else []


def save_log(entries: list[dict]) -> None:
    save_json(ACTIVITY_PATH, entries[:MAX_ENTRIES])


def log_event(device_name: str, action: str, detail: str = "") -> None:
    entries = load_log()
    entries.insert(
        0,
        {
            "time": datetime.now().isoformat(timespec="seconds"),
            "device": str(device_name)[:80],
            "action": str(action)[:32],
            "detail": str(detail)[:240],
        },
    )
    save_log(entries)


def get_log() -> list[dict]:
    return load_log()


def clear_log() -> None:
    save_log([])
