"""Family Shield Flask API and local dashboard."""

from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone

from flask import Flask, Response, jsonify, request

from config import APP_VERSION, DEMO_MODE, FRONTEND_DIR, MODE, ensure_data_dir
from devices import add_device, delete_device, get_devices, sync_devices, update_device
from dns_filter import (
    add_custom_category,
    add_custom_domain,
    get_all_categories,
    get_all_domains,
    remove_custom_category,
    remove_custom_domain,
    set_blocked_categories,
)
from firewall import pause_device, unpause_device
from logger import clear_log, get_log, log_event
from scheduler import clear_schedule, set_schedule
from validation import (
    normalize_category_id,
    normalize_hostname,
    normalize_ipv4,
    normalize_mac,
    validate_time,
)


ALLOWED_PROFILES = {"Unassigned", "Child", "Teen", "Adult"}


class ApiNotFoundError(Exception):
    """Raised when an API resource does not exist."""


def create_app(testing: bool = False) -> Flask:
    ensure_data_dir()
    app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="/static")
    app.config.update(TESTING=testing, MAX_CONTENT_LENGTH=64 * 1024)

    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "connect-src 'self'; "
            "img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "script-src 'self' 'unsafe-inline'"
        )
        return response

    @app.errorhandler(ValueError)
    def handle_value_error(error):
        return jsonify({"error": str(error)}), 400

    @app.errorhandler(ApiNotFoundError)
    def handle_api_not_found(error):
        return jsonify({"error": str(error)}), 404

    @app.errorhandler(404)
    def handle_not_found(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found"}), 404
        return app.send_static_file("index.html")

    def json_body() -> dict:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("A JSON object is required")
        return data

    def find_device(mac: str) -> dict | None:
        return next((device for device in get_devices() if device["mac"] == mac), None)

    def require_device(mac: str) -> dict:
        device = find_device(mac)
        if device is None:
            raise ApiNotFoundError("Device not found")
        return device

    def validate_profile(value: object) -> str:
        profile = str(value or "Unassigned")
        if profile not in ALLOWED_PROFILES:
            raise ValueError("Unknown device profile")
        return profile

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/health")
    def api_health():
        return jsonify(
            {
                "status": "ok",
                "version": APP_VERSION,
                "mode": MODE,
                "router_actions_enabled": not DEMO_MODE,
            }
        )

    @app.get("/api/devices")
    def api_get_devices():
        sync_devices()
        return jsonify(get_devices())

    @app.post("/api/devices")
    def api_add_device():
        data = json_body()
        mac = normalize_mac(data.get("mac", ""))
        name = str(data.get("name", "")).strip()
        if not name or len(name) > 80:
            raise ValueError("Device name must contain 1 to 80 characters")
        profile = validate_profile(data.get("profile", "Unassigned"))
        hostname = normalize_hostname(data.get("hostname"))
        ip_address = normalize_ipv4(data.get("ip"))
        online_value = data.get("online", True)
        if not isinstance(online_value, bool):
            raise ValueError("Online status must be true or false")
        add_device(
            mac,
            {
                "name": name,
                "profile": profile,
                "hostname": hostname,
                "ip": ip_address,
                "online": online_value,
            },
        )
        device = require_device(mac)
        log_event(name, "device_added", "Device added manually")
        return jsonify({"status": "created", "device": device}), 201

    @app.post("/api/devices/scan")
    def api_scan_devices():
        before = {device["mac"] for device in get_devices()}
        sync_devices()
        devices = get_devices()
        after = {device["mac"] for device in devices}
        return jsonify(
            {
                "status": "ok",
                "mode": MODE,
                "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "discovered": len(after - before),
                "total": len(devices),
                "online": sum(bool(device.get("online")) for device in devices),
            }
        )

    @app.patch("/api/devices/<mac>")
    def api_update_device(mac: str):
        mac = normalize_mac(mac)
        require_device(mac)
        data = json_body()
        fields: dict = {}
        if "name" in data:
            name = str(data["name"]).strip()
            if not name or len(name) > 80:
                raise ValueError("Device name must contain 1 to 80 characters")
            fields["name"] = name
        if "profile" in data:
            fields["profile"] = validate_profile(data["profile"])
        if not fields:
            raise ValueError("No supported device fields were provided")
        update_device(mac, fields)
        return jsonify({"status": "ok", "device": find_device(mac)})

    @app.delete("/api/devices/<mac>")
    def api_delete_device(mac: str):
        mac = normalize_mac(mac)
        device = require_device(mac)
        unpause_device(mac)
        clear_schedule(mac)
        set_blocked_categories(mac, [])
        delete_device(mac)
        log_event(device["name"], "device_removed", "Device removed from the dashboard")
        return jsonify({"status": "deleted"})

    @app.post("/api/devices/<mac>/pause")
    def api_pause(mac: str):
        mac = normalize_mac(mac)
        require_device(mac)
        pause_device(mac)
        update_device(mac, {"paused": True})
        device = find_device(mac)
        log_event(device["name"] if device else mac, "paused", "Internet access paused")
        return jsonify({"status": "paused"})

    @app.post("/api/devices/<mac>/unpause")
    def api_unpause(mac: str):
        mac = normalize_mac(mac)
        require_device(mac)
        unpause_device(mac)
        update_device(mac, {"paused": False})
        device = find_device(mac)
        log_event(device["name"] if device else mac, "unpaused", "Internet access restored")
        return jsonify({"status": "unpaused"})

    @app.post("/api/devices/<mac>/schedule")
    def api_set_schedule(mac: str):
        mac = normalize_mac(mac)
        require_device(mac)
        data = json_body()
        enabled = bool(data.get("enabled", True))
        block_from = data.get("block_from")
        block_until = data.get("block_until")
        if enabled:
            block_from = validate_time(block_from)
            block_until = validate_time(block_until)
            if block_from == block_until:
                raise ValueError("Block start and end times must be different")
        else:
            block_from = validate_time(block_from) if block_from else None
            block_until = validate_time(block_until) if block_until else None
        set_schedule(mac, block_from, block_until, enabled)
        schedule = {"enabled": enabled, "block_from": block_from, "block_until": block_until}
        update_device(mac, {"schedule": schedule})
        device = find_device(mac)
        name = device["name"] if device else mac
        if enabled:
            log_event(name, "schedule_on", f"Schedule set: {block_from} - {block_until}")
        else:
            log_event(name, "schedule_off", "Schedule disabled")
        return jsonify({"status": "ok", "schedule": schedule})

    @app.post("/api/devices/<mac>/categories")
    def api_set_categories(mac: str):
        mac = normalize_mac(mac)
        require_device(mac)
        data = json_body()
        categories = data.get("categories", [])
        if not isinstance(categories, list) or not all(isinstance(value, str) for value in categories):
            raise ValueError("Categories must be a list of category IDs")
        set_blocked_categories(mac, categories)
        update_device(mac, {"blocked_categories": categories})
        device = find_device(mac)
        name = device["name"] if device else mac
        if categories:
            log_event(name, "blocked", f"Categories blocked: {', '.join(categories)}")
        else:
            log_event(name, "unblocked", "All content filters removed")
        return jsonify({"status": "ok", "categories": categories})

    @app.get("/api/summary")
    def api_summary():
        sync_devices()
        devices = get_devices()
        return jsonify(
            {
                "total": len(devices),
                "online": sum(bool(device.get("online")) for device in devices),
                "paused": sum(bool(device.get("paused")) for device in devices),
                "protected": sum(
                    bool(
                        device.get("paused")
                        or device.get("blocked_categories")
                        or device.get("schedule", {}).get("enabled")
                    )
                    for device in devices
                ),
            }
        )

    @app.get("/api/domains")
    def api_get_domains():
        return jsonify(get_all_domains())

    @app.post("/api/domains/<category>")
    def api_add_domain(category: str):
        domain = add_custom_domain(category, json_body().get("domain", ""))
        return jsonify({"status": "ok", "domain": domain})

    @app.delete("/api/domains/<category>/<path:domain>")
    def api_remove_domain(category: str, domain: str):
        domain = remove_custom_domain(category, domain)
        return jsonify({"status": "ok", "domain": domain})

    @app.get("/api/categories")
    def api_get_all_categories():
        return jsonify(get_all_categories())

    @app.post("/api/categories")
    def api_add_category():
        data = json_body()
        category_id = normalize_category_id(data.get("id", ""))
        label = str(data.get("label", "")).strip()
        icon = str(data.get("icon", "📁")).strip() or "📁"
        if not label or len(label) > 40:
            raise ValueError("Category label must contain 1 to 40 characters")
        if len(icon) > 8:
            raise ValueError("Category icon is too long")
        add_custom_category(category_id, label, icon)
        return jsonify({"status": "ok", "category": {"id": category_id, "label": label, "icon": icon}})

    @app.delete("/api/categories/<category_id>")
    def api_remove_category(category_id: str):
        remove_custom_category(category_id)
        return jsonify({"status": "ok"})

    @app.get("/api/activity")
    def api_activity():
        return jsonify(get_log())

    @app.get("/api/activity/export.csv")
    def api_export_activity():
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=["time", "device", "action", "detail"])
        writer.writeheader()
        writer.writerows(get_log())
        return Response(
            "\ufeff" + output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=family-shield-activity.csv"},
        )

    @app.post("/api/activity/clear")
    def api_clear_activity():
        clear_log()
        return jsonify({"status": "cleared"})

    return app


app = create_app()


if __name__ == "__main__":
    default_host = "127.0.0.1" if DEMO_MODE else "0.0.0.0"
    app.run(
        host=os.getenv("FAMILY_SHIELD_HOST", default_host),
        port=int(os.getenv("FAMILY_SHIELD_PORT", "5000")),
        debug=False,
    )
