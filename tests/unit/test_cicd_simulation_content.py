"""Unit tests for CI/CD simulation content helpers."""

from __future__ import annotations

import unittest

from app_core.learning.cicd_simulation_content_service import (
    validate_quiz_submission,
    validate_stage_order,
)
from app_core.learning.cicd_simulation_defaults import build_default_cicd_simulation_content


class CicdSimulationContentTests(unittest.TestCase):
    def setUp(self):
        self.content = build_default_cicd_simulation_content()

    def test_quiz_pass_at_six_of_eight(self):
        answers = {}
        for question in self.content["quizQuestions"]:
            answers[question["id"]] = question["correctOptionId"]
        answers[self.content["quizQuestions"][0]["id"]] = "a"
        answers[self.content["quizQuestions"][1]["id"]] = "a"
        result = validate_quiz_submission(self.content, answers)
        self.assertEqual(result["correct"], 6)
        self.assertTrue(result["passed"])

    def test_quiz_fail_below_threshold(self):
        answers = {q["id"]: "a" for q in self.content["quizQuestions"]}
        result = validate_quiz_submission(self.content, answers)
        self.assertFalse(result["passed"])

    def test_stage_order_validation(self):
        ok = validate_stage_order(self.content, ["setup", "build", "test", "package", "deploy"])
        self.assertTrue(ok["correct"])
        bad = validate_stage_order(self.content, ["build", "setup", "test", "package", "deploy"])
        self.assertFalse(bad["correct"])


if __name__ == "__main__":
    unittest.main()
