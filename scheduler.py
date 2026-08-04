"""Daily OpenWRT schedule management."""

from __future__ import annotations

import subprocess

from config import DEMO_MODE
from validation import normalize_mac, validate_time


def get_crontab() -> str:
    if DEMO_MODE:
        return ""
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
    return result.stdout if result.returncode == 0 else ""


def set_crontab(content: str) -> None:
    if DEMO_MODE:
        return
    subprocess.run(
        ["crontab", "-"],
        input=content,
        capture_output=True,
        text=True,
        check=False,
    )


def remove_device_crons(mac: str) -> None:
    mac = normalize_mac(mac)
    tag = f"# family-shield:{mac}"
    filtered = [line for line in get_crontab().splitlines() if tag not in line]
    set_crontab("\n".join(filtered) + "\n")


def time_to_cron(time_str: str) -> str:
    hours, minutes = validate_time(time_str).split(":")
    return f"{int(minutes)} {int(hours)}"


def set_schedule(mac: str, block_from: str, block_until: str, enabled: bool = True) -> None:
    mac = normalize_mac(mac)
    remove_device_crons(mac)
    if not enabled:
        return
    block_from = validate_time(block_from)
    block_until = validate_time(block_until)
    if block_from == block_until:
        raise ValueError("Block start and end times must be different")
    if DEMO_MODE:
        return

    tag = f"# family-shield:{mac}"
    pause_command = f"nft add rule inet family_shield forward ether saddr {mac} drop"
    unpause_command = (
        "nft -a list chain inet family_shield forward "
        f"| grep '{mac}' | grep -o 'handle [0-9]*' | awk '{{print $2}}' "
        "| xargs -r -I{} nft delete rule inet family_shield forward handle {}"
    )
    block_line = f"{time_to_cron(block_from)} * * * {pause_command} {tag}"
    unblock_line = f"{time_to_cron(block_until)} * * * {unpause_command} {tag}"
    current = get_crontab().rstrip("\n")
    set_crontab(f"{current}\n{block_line}\n{unblock_line}\n")


def get_schedules() -> list[str]:
    return [line for line in get_crontab().splitlines() if "# family-shield:" in line]


def clear_schedule(mac: str) -> None:
    remove_device_crons(mac)
