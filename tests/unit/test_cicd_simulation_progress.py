"""Unit tests for CI/CD simulation progress helpers."""

from __future__ import annotations

import unittest

from app_core.learning.cicd_simulation_progress_service import (
    build_quiz_attempt_snapshot,
    normalize_progress,
)


class CicdSimulationProgressTests(unittest.TestCase):
    def test_build_quiz_attempt_snapshot_omits_feedback(self):
        result = {
            "passed": False,
            "correct": 3,
            "total": 8,
            "passCount": 6,
            "results": [
                {
                    "questionId": "q1",
                    "correct": False,
                    "chosenOptionId": "a",
                    "correctOptionId": "b",
                    "feedback": "The correct answer was leaked here.",
                }
            ],
        }
        snapshot = build_quiz_attempt_snapshot(result)
        self.assertFalse(snapshot["passed"])
        self.assertEqual(snapshot["correct"], 3)
        self.assertEqual(len(snapshot["results"]), 1)
        self.assertNotIn("feedback", snapshot["results"][0])
        self.assertNotIn("correctOptionId", snapshot["results"][0])

    def test_normalize_progress_keeps_quiz_last_attempt(self):
        raw = {
            "quizComplete": True,
            "quizLastAttempt": {
                "passed": True,
                "correct": 8,
                "total": 8,
                "results": [{"questionId": "q1", "correct": True, "chosenOptionId": "a"}],
            },
        }
        progress = normalize_progress(raw)
        self.assertTrue(progress["quizComplete"])
        self.assertEqual(progress["quizLastAttempt"]["correct"], 8)


if __name__ == "__main__":
    unittest.main()
