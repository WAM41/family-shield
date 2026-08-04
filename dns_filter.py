"""Domain category management and dnsmasq configuration generation."""

from __future__ import annotations

import subprocess

from config import (
    CUSTOM_CATEGORIES_PATH,
    CUSTOM_DOMAINS_PATH,
    DEMO_MODE,
    DNSMASQ_CONF,
    DNS_RULES_PATH,
)
from storage import load_json, save_json
from validation import normalize_category_id, normalize_domain, normalize_mac


AVAILABLE_CATEGORIES = [
    {"id": "social", "label": "Social Media", "icon": "📱"},
    {"id": "gaming", "label": "Online Gaming", "icon": "🎮"},
    {"id": "ads", "label": "Advertising", "icon": "📣"},
]

BUILTIN_DOMAINS = {
    "social": [
        "facebook.com",
        "instagram.com",
        "tiktok.com",
        "snapchat.com",
        "twitter.com",
        "x.com",
        "reddit.com",
        "discord.com",
    ],
    "gaming": [
        "roblox.com",
        "fortnite.com",
        "steampowered.com",
        "epicgames.com",
        "minecraft.net",
        "leagueoflegends.com",
        "valorant.com",
    ],
    "ads": [
        "doubleclick.net",
        "googleadservices.com",
        "googlesyndication.com",
        "adnxs.com",
        "adsrvr.org",
        "moatads.com",
        "scorecardresearch.com",
    ],
}


def load_custom_domains() -> dict[str, list[str]]:
    value = load_json(CUSTOM_DOMAINS_PATH, {})
    return value if isinstance(value, dict) else {}


def save_custom_domains(data: dict[str, list[str]]) -> None:
    save_json(CUSTOM_DOMAINS_PATH, data)


def load_custom_categories() -> list[dict]:
    value = load_json(CUSTOM_CATEGORIES_PATH, [])
    return value if isinstance(value, list) else []


def save_custom_categories(data: list[dict]) -> None:
    save_json(CUSTOM_CATEGORIES_PATH, data)


def get_all_categories() -> list[dict]:
    return AVAILABLE_CATEGORIES + load_custom_categories()


def category_exists(category_id: str) -> bool:
    return any(category["id"] == category_id for category in get_all_categories())


def add_custom_category(category_id: str, label: str, icon: str) -> None:
    category_id = normalize_category_id(category_id)
    if category_exists(category_id):
        raise ValueError("A category with this ID already exists")
    categories = load_custom_categories()
    categories.append({"id": category_id, "label": label.strip(), "icon": icon.strip() or "📁"})
    save_custom_categories(categories)


def remove_custom_category(category_id: str) -> None:
    category_id = normalize_category_id(category_id)
    if any(category["id"] == category_id for category in AVAILABLE_CATEGORIES):
        raise ValueError("Built-in categories cannot be deleted")
    categories = [category for category in load_custom_categories() if category["id"] != category_id]
    save_custom_categories(categories)
    domains = load_custom_domains()
    domains.pop(category_id, None)
    domains.pop(f"__removed_{category_id}", None)
    save_custom_domains(domains)
    rules = load_dns_rules()
    for mac in rules:
        rules[mac] = [value for value in rules[mac] if value != category_id]
    save_dns_rules(rules)
    rebuild_dnsmasq_conf()


def add_custom_domain(category: str, domain: str) -> str:
    category = normalize_category_id(category)
    if not category_exists(category):
        raise ValueError("Unknown category")
    domain = normalize_domain(domain)
    data = load_custom_domains()
    data.setdefault(category, [])
    if domain not in data[category] and domain not in BUILTIN_DOMAINS.get(category, []):
        data[category].append(domain)
    removed_key = f"__removed_{category}"
    if domain in data.get(removed_key, []):
        data[removed_key].remove(domain)
    save_custom_domains(data)
    rebuild_dnsmasq_conf()
    return domain


def remove_custom_domain(category: str, domain: str) -> str:
    category = normalize_category_id(category)
    if not category_exists(category):
        raise ValueError("Unknown category")
    domain = normalize_domain(domain)
    data = load_custom_domains()
    removed_key = f"__removed_{category}"
    if domain in BUILTIN_DOMAINS.get(category, []):
        data.setdefault(removed_key, [])
        if domain not in data[removed_key]:
            data[removed_key].append(domain)
    elif domain in data.get(category, []):
        data[category].remove(domain)
    save_custom_domains(data)
    rebuild_dnsmasq_conf()
    return domain


def get_all_domains() -> dict[str, dict[str, list[str]]]:
    custom = load_custom_domains()
    result: dict[str, dict[str, list[str]]] = {}
    for category in get_all_categories():
        category_id = category["id"]
        removed = custom.get(f"__removed_{category_id}", [])
        built_in = [domain for domain in BUILTIN_DOMAINS.get(category_id, []) if domain not in removed]
        result[category_id] = {
            "builtin": built_in,
            "custom": custom.get(category_id, []),
        }
    return result


def load_dns_rules() -> dict[str, list[str]]:
    value = load_json(DNS_RULES_PATH, {})
    return value if isinstance(value, dict) else {}


def save_dns_rules(rules: dict[str, list[str]]) -> None:
    save_json(DNS_RULES_PATH, rules)


def rebuild_dnsmasq_conf() -> None:
    rules = load_dns_rules()
    blocked_categories = {category for categories in rules.values() for category in categories}
    custom = load_custom_domains()
    lines = ["# Generated by Family Shield - do not edit manually"]
    for category in sorted(blocked_categories):
        removed = custom.get(f"__removed_{category}", [])
        domains = [domain for domain in BUILTIN_DOMAINS.get(category, []) if domain not in removed]
        domains.extend(custom.get(category, []))
        lines.append(f"\n# Category: {category}")
        for domain in dict.fromkeys(domains):
            lines.append(f"address=/{domain}/0.0.0.0")
            lines.append(f"address=/{domain}/::")
    DNSMASQ_CONF.parent.mkdir(parents=True, exist_ok=True)
    DNSMASQ_CONF.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not DEMO_MODE:
        subprocess.run(["/etc/init.d/dnsmasq", "restart"], capture_output=True, check=False)


def set_blocked_categories(mac: str, categories: list[str]) -> None:
    mac = normalize_mac(mac)
    allowed = {category["id"] for category in get_all_categories()}
    normalized = list(dict.fromkeys(normalize_category_id(value) for value in categories))
    unknown = [value for value in normalized if value not in allowed]
    if unknown:
        raise ValueError(f"Unknown categories: {', '.join(unknown)}")
    rules = load_dns_rules()
    rules[mac] = normalized
    save_dns_rules(rules)
    rebuild_dnsmasq_conf()


def get_blocked_categories(mac: str) -> list[str]:
    return load_dns_rules().get(normalize_mac(mac), [])
