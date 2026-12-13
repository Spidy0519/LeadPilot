"""API and unit tests for the LeadPilot FastAPI backend."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import backend  # noqa: E402,F401  # ensure optional JSON backends fall back cleanly
from fastapi.testclient import TestClient  # noqa: E402

from backend import db, gemini  # noqa: E402
from backend.main import app  # noqa: E402


class InMemoryLeadStore:
    """Minimal in-memory fake of backend.db for isolated FastAPI tests."""

    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}
        self._counter = 0

    def create_lead(self, lead_data: dict) -> dict:
        self._counter += 1
        lead_id = f"lead-{self._counter}"
        row = {"id": lead_id, "created_at": f"2026-12-13T12:00:0{self._counter}Z", **lead_data}
        self.rows[lead_id] = row
        return dict(row)

    def list_leads(self, limit: int | None = None) -> list[dict]:
        ordered = sorted(
            self.rows.values(),
            key=lambda r: (r.get("score") or 0, r.get("created_at") or ""),
            reverse=True,
        )
        if limit is not None:
            ordered = ordered[:limit]
        return [dict(r) for r in ordered]

    def get_lead(self, lead_id: str) -> dict | None:
        row = self.rows.get(lead_id)
        return dict(row) if row else None

    def update_lead(self, lead_id: str, updates: dict) -> dict | None:
        if lead_id not in self.rows:
            return None
        self.rows[lead_id].update(updates)
        return dict(self.rows[lead_id])


class TestLeadPilotAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.store = InMemoryLeadStore()
        self.client = TestClient(app)
        self.admin_key = "test-admin-secret"
        self.env_patch = patch.dict(
            os.environ,
            {"ADMIN_KEY": self.admin_key, "GEMINI_API_KEY": ""},
        )
        self.env_patch.start()

        self.db_patches = [
            patch.object(db, "create_lead", side_effect=self.store.create_lead),
            patch.object(db, "list_leads", side_effect=self.store.list_leads),
            patch.object(db, "get_lead", side_effect=self.store.get_lead),
            patch.object(db, "update_lead", side_effect=self.store.update_lead),
        ]
        for p in self.db_patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.db_patches:
            p.stop()
        self.env_patch.stop()

    def test_health_and_meta(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})
        self.assertEqual(self.client.head("/api/health").status_code, 200)

        meta = self.client.get("/api/meta")
        self.assertEqual(meta.status_code, 200)
        self.assertIn("categories", meta.json())
        self.assertIn("Lead Source", meta.json()["categories"])

    def test_frontend_routes_served(self) -> None:
        index_resp = self.client.get("/")
        self.assertEqual(index_resp.status_code, 200)
        self.assertIn("LeadPilot", index_resp.text)
        self.assertEqual(self.client.head("/").status_code, 200)

        dash_resp = self.client.get("/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        self.assertIn("Counsellor Dashboard", dash_resp.text)
        self.assertEqual(self.client.get("/dashboard/").status_code, 200)
        self.assertEqual(self.client.get("/favicon.ico").status_code, 200)

        for asset in ("/style.css", "/form.js", "/dashboard.js"):
            asset_resp = self.client.get(asset)
            self.assertEqual(asset_resp.status_code, 200)

    def test_submit_lead_rejects_bad_phone_and_missing_consent(self) -> None:
        bad_phone = self.client.post(
            "/api/leads",
            json={
                "name": "Aarav",
                "phone": "12345",
                "course": "NEET",
                "consent": True,
            },
        )
        self.assertEqual(bad_phone.status_code, 422)

        no_consent = self.client.post(
            "/api/leads",
            json={
                "name": "Aarav",
                "phone": "9876543210",
                "course": "NEET",
                "consent": False,
            },
        )
        self.assertEqual(no_consent.status_code, 422)

    def test_submit_and_list_leads_with_admin_auth(self) -> None:
        res1 = self.client.post(
            "/api/leads",
            json={
                "name": "Priya",
                "phone": "+91 98765-43210",
                "course": "Data Science",
                "occupation": "Working Professional",
                "lead_source": "Reference",
                "total_visits": 5,
                "time_spent": 1500,
                "pages_per_visit": 4.0,
                "consent": True,
            },
        )
        self.assertEqual(res1.status_code, 201)
        lead1 = res1.json()
        self.assertEqual(lead1["label"], "Hot")
        self.assertEqual(lead1["phone"], "+919876543210")
        self.assertEqual(len(lead1["reasons"]), 3)

        res2 = self.client.post(
            "/api/leads",
            json={
                "name": "Karthik",
                "phone": "9123456789",
                "course": "JEE",
                "occupation": "Select",
                "lead_source": "Direct Traffic",
                "total_visits": 1,
                "time_spent": 10,
                "pages_per_visit": 1.0,
                "consent": True,
            },
        )
        self.assertEqual(res2.status_code, 201)
        self.assertEqual(res2.json()["label"], "Cold")

        # Dashboard endpoints fail without admin key or with wrong key.
        self.assertEqual(self.client.get("/api/leads").status_code, 401)
        self.assertEqual(
            self.client.get("/api/leads", headers={"x-admin-key": "wrong"}).status_code,
            401,
        )

        listed = self.client.get(
            "/api/leads?limit=5", headers={"x-admin-key": self.admin_key}
        )
        self.assertEqual(listed.status_code, 200)
        leads = listed.json()
        self.assertEqual(len(leads), 2)
        self.assertGreaterEqual(leads[0]["score"], leads[1]["score"])
        self.assertEqual(leads[0]["name"], "Priya")

    def test_generate_message_fallback_and_no_phone_in_prompt(self) -> None:
        created = self.client.post(
            "/api/leads",
            json={
                "name": "Divya Ramesh",
                "phone": "9988776655",
                "course": "Python Bootcamp",
                "occupation": "Student",
                "lead_source": "Google",
                "total_visits": 3,
                "time_spent": 700,
                "pages_per_visit": 2.5,
                "consent": True,
            },
        ).json()
        lead_id = created["id"]

        prompt = gemini.build_prompt(
            name=created["name"],
            course=created["course"],
            label=created["label"],
            language="tanglish",
        )
        self.assertNotIn("9988776655", prompt)
        self.assertIn("Divya", prompt)

        # Should fail without admin key
        unauth = self.client.post(f"/api/leads/{lead_id}/message?lang=tanglish")
        self.assertEqual(unauth.status_code, 401)

        # With GEMINI_API_KEY empty, fallback template must still succeed
        resp = self.client.post(
            f"/api/leads/{lead_id}/message?lang=tanglish",
            headers={"x-admin-key": self.admin_key},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["source"], "fallback")
        self.assertEqual(body["language"], "tanglish")
        self.assertIn("Divya", body["message"])
        self.assertEqual(body["lead"]["message"], body["message"])

    def test_update_lead_status(self) -> None:
        created = self.client.post(
            "/api/leads",
            json={
                "name": "Meena",
                "phone": "9876501234",
                "course": "UPSC",
                "consent": True,
            },
        ).json()
        lead_id = created["id"]

        self.assertEqual(
            self.client.patch(
                f"/api/leads/{lead_id}", json={"status": "contacted"}
            ).status_code,
            401,
        )

        bad_status = self.client.patch(
            f"/api/leads/{lead_id}",
            json={"status": "unknown_status"},
            headers={"x-admin-key": self.admin_key},
        )
        self.assertEqual(bad_status.status_code, 422)

        updated = self.client.patch(
            f"/api/leads/{lead_id}",
            json={"status": "contacted"},
            headers={"x-admin-key": self.admin_key},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["status"], "contacted")

    def test_scoring_error_returns_json_500(self) -> None:
        with patch("backend.main.score_lead", side_effect=RuntimeError("boom")):
            resp = self.client.post(
                "/api/leads",
                json={
                    "name": "Meena",
                    "phone": "9876501234",
                    "course": "UPSC",
                    "consent": True,
                },
            )
        self.assertEqual(resp.status_code, 500)
        self.assertIn("Lead scoring error: boom", resp.json()["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
