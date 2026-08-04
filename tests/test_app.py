from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

TEST_DIRECTORY = tempfile.TemporaryDirectory()
os.environ["FAMILY_SHIELD_MODE"] = "demo"
os.environ["FAMILY_SHIELD_DATA_DIR"] = TEST_DIRECTORY.name

from app import create_app  # noqa: E402
from config import DATA_DIR, DEVICES_PATH  # noqa: E402


SAMPLE_DEVICES = {
    "02:42:ac:11:00:02": {
        "name": "Test PC",
        "hostname": "test-pc",
        "ip": "192.168.8.21",
        "online": True,
        "profile": "Teen",
        "paused": False,
        "hidden": False,
        "blocked_categories": [],
        "schedule": {"enabled": False, "block_from": "22:00", "block_until": "06:00"},
    }
}


class FamilyShieldApiTests(unittest.TestCase):
    def setUp(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        for path in DATA_DIR.glob("*.json"):
            path.unlink()
        DEVICES_PATH.write_text(json.dumps(SAMPLE_DEVICES), encoding="utf-8")
        self.client = create_app(testing=True).test_client()

    def test_dashboard_and_health_are_available(self):
        dashboard = self.client.get("/")
        health = self.client.get("/api/health")
        try:
            self.assertEqual(dashboard.status_code, 200)
            self.assertIn(b"Family Shield", dashboard.data)
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.get_json()["mode"], "demo")
            self.assertFalse(health.get_json()["router_actions_enabled"])
        finally:
            dashboard.close()
            health.close()

    def test_device_summary_uses_demo_fixture(self):
        devices = self.client.get("/api/devices").get_json()
        summary = self.client.get("/api/summary").get_json()
        self.assertEqual(len(devices), 1)
        self.assertTrue(devices[0]["online"])
        self.assertEqual(summary, {"online": 1, "paused": 0, "protected": 0, "total": 1})

    def test_pause_and_unpause_are_recorded_without_router_commands(self):
        mac = "02:42:ac:11:00:02"
        self.assertEqual(self.client.post(f"/api/devices/{mac}/pause").status_code, 200)
        self.assertTrue(self.client.get("/api/devices").get_json()[0]["paused"])
        self.assertEqual(self.client.post(f"/api/devices/{mac}/unpause").status_code, 200)
        self.assertFalse(self.client.get("/api/devices").get_json()[0]["paused"])
        self.assertEqual(len(self.client.get("/api/activity").get_json()), 2)

    def test_invalid_mac_is_rejected(self):
        response = self.client.post("/api/devices/not-a-mac/pause")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "Invalid MAC address")

    def test_manual_device_can_be_added_with_validated_network_data(self):
        response = self.client.post(
            "/api/devices",
            json={
                "name": "Study Laptop",
                "mac": "02-42-AC-11-00-20",
                "hostname": "Study-Laptop",
                "ip": "192.168.8.25",
                "profile": "Teen",
                "online": True,
            },
        )
        self.assertEqual(response.status_code, 201)
        device = response.get_json()["device"]
        self.assertEqual(device["mac"], "02:42:ac:11:00:20")
        self.assertEqual(device["hostname"], "study-laptop")
        self.assertEqual(device["ip"], "192.168.8.25")
        self.assertTrue(device["online"])
        self.assertEqual(self.client.get("/api/activity").get_json()[0]["action"], "device_added")

    def test_duplicate_device_and_invalid_ip_are_rejected(self):
        duplicate = self.client.post(
            "/api/devices",
            json={"name": "Duplicate", "mac": "02:42:ac:11:00:02", "online": True},
        )
        invalid_ip = self.client.post(
            "/api/devices",
            json={"name": "Bad IP", "mac": "02:42:ac:11:00:30", "ip": "999.1.1.1"},
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("already exists", duplicate.get_json()["error"])
        self.assertEqual(invalid_ip.status_code, 400)
        self.assertIn("valid IPv4", invalid_ip.get_json()["error"])

    def test_unknown_device_returns_404_without_creating_a_record(self):
        response = self.client.post("/api/devices/02:42:ac:11:00:99/pause")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "Device not found")
        self.assertEqual(len(self.client.get("/api/devices").get_json()), 1)

    def test_removed_device_is_forgotten_and_can_be_discovered_again(self):
        response = self.client.delete("/api/devices/02:42:ac:11:00:02")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/devices").get_json(), [])
        persisted = json.loads(DEVICES_PATH.read_text(encoding="utf-8"))
        self.assertNotIn("02:42:ac:11:00:02", persisted)
        self.assertEqual(self.client.get("/api/activity").get_json()[0]["action"], "device_removed")

    def test_scan_endpoint_reports_demo_inventory(self):
        response = self.client.post("/api/devices/scan")
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["mode"], "demo")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["online"], 1)
        self.assertEqual(result["discovered"], 0)

    def test_schedule_validation_rejects_equal_times(self):
        response = self.client.post(
            "/api/devices/02:42:ac:11:00:02/schedule",
            json={"enabled": True, "block_from": "22:00", "block_until": "22:00"},
        )
        self.assertEqual(response.status_code, 400)

    def test_custom_domain_is_normalized(self):
        response = self.client.post("/api/domains/social", json={"domain": "https://www.Example.com/path"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["domain"], "example.com")
        domains = self.client.get("/api/domains").get_json()
        self.assertIn("example.com", domains["social"]["custom"])

    def test_activity_log_can_be_exported_as_csv(self):
        self.client.post("/api/devices/02:42:ac:11:00:02/pause")
        response = self.client.get("/api/activity/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.content_type)
        self.assertIn("family-shield-activity.csv", response.headers["Content-Disposition"])
        text = response.data.decode("utf-8-sig")
        self.assertIn("time,device,action,detail", text)
        self.assertIn("Test PC,paused,Internet access paused", text)

    def test_security_headers_are_present(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])


if __name__ == "__main__":
    unittest.main()
