"""Runtime configuration for Family Shield.

The application uses OpenWRT paths on a router and a project-local data
directory everywhere else.  This makes the same code safe to demonstrate on a
developer laptop without attempting to modify the host firewall or DNS setup.
"""

from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

_openwrt_detected = os.name == "posix" and Path("/etc/openwrt_release").exists()
MODE = os.getenv("FAMILY_SHIELD_MODE", "openwrt" if _openwrt_detected else "demo").lower()
if MODE not in {"demo", "openwrt"}:
    raise RuntimeError("FAMILY_SHIELD_MODE must be 'demo' or 'openwrt'")

DEMO_MODE = MODE == "demo"
default_data_dir = BASE_DIR / "data" if DEMO_MODE else Path("/etc/family-shield")
DATA_DIR = Path(os.getenv("FAMILY_SHIELD_DATA_DIR", str(default_data_dir))).expanduser()

DEVICES_PATH = DATA_DIR / "devices.json"
ACTIVITY_PATH = DATA_DIR / "activity.json"
DNS_RULES_PATH = DATA_DIR / "dns_rules.json"
CUSTOM_DOMAINS_PATH = DATA_DIR / "custom_domains.json"
CUSTOM_CATEGORIES_PATH = DATA_DIR / "custom_categories.json"
DNSMASQ_CONF = (
    DATA_DIR / "family-shield-dnsmasq.conf"
    if DEMO_MODE
    else Path(os.getenv("FAMILY_SHIELD_DNSMASQ_CONF", "/etc/dnsmasq.d/family-shield.conf"))
)

APP_VERSION = "1.2.0"


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
