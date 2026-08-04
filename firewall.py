"""OpenWRT nftables integration.

Router commands are deliberately disabled in demo mode.  Device state is still
updated by the application, which makes local demonstrations safe and useful.
"""

from __future__ import annotations

import re
import subprocess

from config import DEMO_MODE
from validation import normalize_mac


def _run(arguments: list[str]) -> subprocess.CompletedProcess[str] | None:
    if DEMO_MODE:
        return None
    return subprocess.run(arguments, capture_output=True, text=True, check=False)


def ensure_chain() -> None:
    if DEMO_MODE:
        return
    _run(["nft", "add", "table", "inet", "family_shield"])
    _run(
        [
            "nft",
            "add",
            "chain",
            "inet",
            "family_shield",
            "forward",
            "{ type filter hook forward priority 0; }",
        ]
    )


def rule_exists(mac: str) -> bool:
    mac = normalize_mac(mac)
    if DEMO_MODE:
        return False
    result = _run(["nft", "list", "chain", "inet", "family_shield", "forward"])
    return bool(result and mac in result.stdout.lower())


def pause_device(mac: str) -> None:
    mac = normalize_mac(mac)
    if DEMO_MODE:
        return
    ensure_chain()
    if not rule_exists(mac):
        _run(
            [
                "nft",
                "add",
                "rule",
                "inet",
                "family_shield",
                "forward",
                "ether",
                "saddr",
                mac,
                "drop",
            ]
        )


def unpause_device(mac: str) -> None:
    mac = normalize_mac(mac)
    if DEMO_MODE:
        return
    ensure_chain()
    result = _run(["nft", "-a", "list", "chain", "inet", "family_shield", "forward"])
    if not result:
        return
    for line in result.stdout.splitlines():
        if mac not in line.lower():
            continue
        handle_match = re.search(r"\bhandle\s+(\d+)\b", line)
        if handle_match:
            _run(
                [
                    "nft",
                    "delete",
                    "rule",
                    "inet",
                    "family_shield",
                    "forward",
                    "handle",
                    handle_match.group(1),
                ]
            )
            return


def get_paused_devices() -> list[str]:
    if DEMO_MODE:
        return []
    result = _run(["nft", "list", "chain", "inet", "family_shield", "forward"])
    if not result:
        return []
    paused: list[str] = []
    for line in result.stdout.splitlines():
        match = re.search(r"ether\s+saddr\s+([0-9a-f:]{17})\s+drop", line.lower())
        if match:
            paused.append(match.group(1))
    return paused
