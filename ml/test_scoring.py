"""Verification tests for LeadPilot ML scoring and reason extraction."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.scoring import _score_to_label, score_lead  # noqa: E402


class TestLeadScoring(unittest.TestCase):
    def test_label_thresholds(self) -> None:
        self.assertEqual(_score_to_label(100), "Hot")
        self.assertEqual(_score_to_label(70), "Hot")
        self.assertEqual(_score_to_label(69), "Warm")
        self.assertEqual(_score_to_label(40), "Warm")
        self.assertEqual(_score_to_label(39), "Cold")
        self.assertEqual(_score_to_label(0), "Cold")

    def test_hot_lead(self) -> None:
        result = score_lead(
            lead_source="Reference",
            occupation="Working Professional",
            total_visits=5,
            time_spent=1500,
            pages_per_visit=4.0,
        )
        self.assertGreaterEqual(result["score"], 70)
        self.assertEqual(result["label"], "Hot")
        self.assertEqual(len(result["reasons"]), 3)

    def test_warm_lead(self) -> None:
        result = score_lead(
            lead_source="Google",
            occupation="Unemployed",
            total_visits=3,
            time_spent=800,
            pages_per_visit=2.0,
        )
        self.assertGreaterEqual(result["score"], 40)
        self.assertLess(result["score"], 70)
        self.assertEqual(result["label"], "Warm")
        self.assertEqual(len(result["reasons"]), 3)

    def test_cold_lead(self) -> None:
        result = score_lead(
            lead_source="Direct Traffic",
            occupation="Select",
            total_visits=1,
            time_spent=10,
            pages_per_visit=1.0,
        )
        self.assertLess(result["score"], 40)
        self.assertEqual(result["label"], "Cold")
        self.assertEqual(len(result["reasons"]), 3)

    def test_missing_and_unseen_values_json_serializable(self) -> None:
        result = score_lead(
            lead_source="Brand New Channel",
            occupation=None,
            total_visits=None,
            time_spent=None,
            pages_per_visit=None,
        )
        self.assertIn(result["label"], {"Hot", "Warm", "Cold"})
        self.assertGreaterEqual(result["score"], 0)
        self.assertLessEqual(result["score"], 100)
        self.assertLessEqual(len(result["reasons"]), 3)
        for reason in result["reasons"]:
            self.assertIn(reason["direction"], {"up", "down"})
            self.assertIsInstance(reason["text"], str)
            self.assertIsInstance(reason["impact"], float)

        serialized = json.dumps(result)
        self.assertIsInstance(serialized, str)


if __name__ == "__main__":
    unittest.main(verbosity=2)
