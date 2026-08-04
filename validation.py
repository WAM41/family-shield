"""Input validation shared by the API and router integrations."""

from __future__ import annotations

import re
from datetime import datetime
from ipaddress import AddressValueError, IPv4Address
from urllib.parse import urlsplit


MAC_PATTERN = re.compile(r"^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$")
CATEGORY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
HOST_PATTERN = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)
DEVICE_HOSTNAME_PATTERN = re.compile(
    r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$"
)


def normalize_mac(value: str) -> str:
    mac = str(value or "").strip().lower().replace("-", ":")
    if not MAC_PATTERN.fullmatch(mac):
        raise ValueError("Invalid MAC address")
    return mac


def validate_time(value: str) -> str:
    try:
        datetime.strptime(str(value), "%H:%M")
    except (TypeError, ValueError) as exc:
        raise ValueError("Time must use HH:MM in 24-hour format") from exc
    return str(value)


def normalize_hostname(value: str | None) -> str | None:
    hostname = str(value or "").strip().lower().rstrip(".")
    if not hostname:
        return None
    if not DEVICE_HOSTNAME_PATTERN.fullmatch(hostname) or ".." in hostname:
        raise ValueError("Enter a valid hostname such as kids-tablet")
    if any(
        len(part) > 63 or part.startswith("-") or part.endswith("-")
        for part in hostname.split(".")
    ):
        raise ValueError("Enter a valid hostname such as kids-tablet")
    return hostname


def normalize_ipv4(value: str | None) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        return str(IPv4Address(raw))
    except AddressValueError as exc:
        raise ValueError("Enter a valid IPv4 address such as 192.168.1.25") from exc


def normalize_category_id(value: str) -> str:
    category_id = str(value or "").strip().lower().replace(" ", "_")
    if not CATEGORY_PATTERN.fullmatch(category_id):
        raise ValueError("Category ID may contain lowercase letters, numbers, hyphens, and underscores")
    return category_id


def normalize_domain(value: str) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        raise ValueError("Domain is required")
    parsed = urlsplit(raw if "://" in raw else f"//{raw}")
    host = (parsed.hostname or "").rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError("Invalid domain") from exc
    if not HOST_PATTERN.fullmatch(host):
        raise ValueError("Enter a valid domain such as example.com")
    return host
