"""Device discovery and persistence."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from config import DEMO_MODE, DEVICES_PATH
from storage import load_json, save_json
from validation import normalize_mac


DEFAULT_DEVICE = {
    "name": "Unknown Device",
    "profile": "Unassigned",
    "paused": False,
    "hidden": False,
    "blocked_categories": [],
    "schedule": {"enabled": False, "block_from": None, "block_until": None},
}


def load_db() -> dict[str, dict]:
    return load_json(DEVICES_PATH, {})


def save_db(data: dict[str, dict]) -> None:
    save_json(DEVICES_PATH, data)


def read_dhcp_leases(path: Path = Path("/tmp/dhcp.leases")) -> dict[str, dict]:
    """Read devices currently leased by dnsmasq on OpenWRT."""
    devices: dict[str, dict] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return devices
    for line in lines:
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            mac = normalize_mac(parts[1])
        except ValueError:
            continue
        devices[mac] = {
            "ip": parts[2],
            "hostname": None if parts[3] == "*" else parts[3],
        }
    return devices


def read_arp_table(path: Path = Path("/proc/net/arp")) -> dict[str, dict]:
    """Read the ARP table to include devices without an active DHCP lease."""
    devices: dict[str, dict] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[1:]
    except OSError:
        return devices
    for line in lines:
        parts = line.split()
        if len(parts) < 4 or parts[3] == "00:00:00:00:00:00":
            continue
        try:
            mac = normalize_mac(parts[3])
        except ValueError:
            continue
        devices[mac] = {"ip": parts[0], "hostname": None}
    return devices


def get_live_devices() -> dict[str, dict]:
    if DEMO_MODE:
        return {
            mac: {
                "ip": record.get("ip", "—"),
                "hostname": record.get("hostname"),
            }
            for mac, record in load_db().items()
            if record.get("online", False) and not record.get("hidden", False)
        }
    live = read_arp_table()
    live.update(read_dhcp_leases())
    return live


def sync_devices() -> None:
    """Register newly detected devices and update their last-seen time."""
    if DEMO_MODE:
        return
    live = get_live_devices()
    db = load_db()
    changed = False
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for mac, info in live.items():
        if mac not in db:
            db[mac] = {
                **DEFAULT_DEVICE,
                "name": info.get("hostname") or "Unknown Device",
            }
            changed = True
        if not db[mac].get("hidden", False):
            db[mac]["last_seen"] = now
            changed = True
    if changed:
        save_db(db)


def get_devices() -> list[dict]:
    live = get_live_devices()
    db = load_db()
    result: list[dict] = []
    for mac in set(db) | set(live):
        stored = {**DEFAULT_DEVICE, **db.get(mac, {})}
        if stored.get("hidden", False):
            continue
        result.append(
            {
                **stored,
                "mac": mac,
                "ip": live.get(mac, {}).get("ip", stored.get("ip", "—")),
                "online": mac in live,
            }
        )
    result.sort(key=lambda device: (not device["online"], device["name"].lower()))
    return result


def add_device(mac: str, fields: dict) -> None:
    """Add a manually registered device without running router commands."""
    mac = normalize_mac(mac)
    db = load_db()
    if mac in db and not db[mac].get("hidden", False):
        raise ValueError("A device with this MAC address already exists")
    online = bool(fields.get("online", False)) if DEMO_MODE else False
    record = {
        **DEFAULT_DEVICE,
        "name": fields.get("name", "Unknown Device"),
        "hostname": fields.get("hostname"),
        "ip": fields.get("ip") or "—",
        "profile": fields.get("profile", "Unassigned"),
        "online": online,
        "hidden": False,
    }
    if online:
        record["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db[mac] = record
    save_db(db)


def update_device(mac: str, fields: dict) -> None:
    mac = normalize_mac(mac)
    db = load_db()
    db[mac] = {**DEFAULT_DEVICE, **db.get(mac, {}), **fields}
    save_db(db)


def delete_device(mac: str) -> None:
    mac = normalize_mac(mac)
    db = load_db()
    db.pop(mac, None)
    save_db(db)
