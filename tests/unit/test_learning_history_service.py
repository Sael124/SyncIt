import unittest

from bson import ObjectId

from app_core.learning.history_schema import LEARNING_HISTORY_EVENT_TYPES
from datetime import datetime, timedelta, timezone

from app_core.learning.history_service import (
    list_learning_history,
    log_learning_activity,
    log_module_opened,
    log_quiz_submitted,
    log_section_viewed,
)
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from tests.fake_collection import FakeLearningHistoryCollection, FakeLearningModulesCollection


class LearningHistoryServiceTests(unittest.TestCase):
    def setUp(self):
        self.history = FakeLearningHistoryCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.user_id = ObjectId()

    def test_log_learning_activity_rejects_unknown_event(self):
        result = log_learning_activity(
            self.history,
            user_id=self.user_id,
            user_email="stu@example.com",
            event_type="invalid.event",
            title="Test",
        )
        self.assertFalse(result["ok"])
        self.assertEqual(len(self.history._docs), 0)

    def test_log_module_opened_stores_event(self):
        result = log_module_opened(
            self.history,
            user_id=self.user_id,
            user_email="stu@example.com",
            module_id="devops-intro",
            module_title="DevOps fundamentals",
        )
        self.assertTrue(result["ok"])
        self.assertEqual(len(self.history._docs), 1)
        row = self.history._docs[0]
        self.assertEqual(row["eventType"], "module.opened")
        self.assertIn("DevOps", row["title"])

    def test_log_section_viewed_uses_module_metadata(self):
        result = log_section_viewed(
            self.history,
            self.modules,
            user_id=self.user_id,
            user_email="stu@example.com",
            module_id="devops-intro",
            section_id="devops-overview",
        )
        self.assertTrue(result["ok"])
        row = self.history._docs[0]
        self.assertEqual(row["eventType"], "section.viewed")
        self.assertEqual(row["moduleId"], "devops-intro")
        self.assertEqual(row["sectionId"], "devops-overview")

    def test_log_quiz_submitted_includes_score(self):
        result = log_quiz_submitted(
            self.history,
            user_id=self.user_id,
            user_email="stu@example.com",
            module_id="devops-intro",
            module_title="DevOps fundamentals",
            score_percent=80,
            submission_id="abc123",
        )
        self.assertTrue(result["ok"])
        row = self.history._docs[0]
        self.assertEqual(row["eventType"], "quiz.submitted")
        self.assertEqual(row["metadata"]["scorePercent"], 80)
        self.assertEqual(row["metadata"]["submissionId"], "abc123")

    def test_supported_event_types_match_schema(self):
        for event in ("module.opened", "section.viewed", "quiz.submitted", "progress.saved"):
            self.assertIn(event, LEARNING_HISTORY_EVENT_TYPES)

    def test_list_learning_history_returns_newest_first(self):
        now = datetime.now(timezone.utc)
        log_module_opened(
            self.history,
            user_id=self.user_id,
            user_email="stu@example.com",
            module_id="devops-intro",
            module_title="DevOps fundamentals",
        )
        older = self.history._docs[0]
        older["occurredAt"] = now - timedelta(hours=2)
        log_quiz_submitted(
            self.history,
            user_id=self.user_id,
            user_email="stu@example.com",
            module_id="devops-intro",
            module_title="DevOps fundamentals",
            score_percent=90,
        )

        result = list_learning_history(
            self.history,
            user_id=self.user_id,
            user_email="stu@example.com",
            limit=10,
        )
        self.assertTrue(result["ok"])
        rows = result["data"]["history"]
        self.assertEqual(len(rows), 2)
        self.assertIn("quiz", rows[0]["title"].lower())
        self.assertTrue(rows[0]["at"].endswith("Z"))
        self.assertEqual(rows[0]["eventType"], "quiz.submitted")

    def test_list_learning_history_respects_limit(self):
        for idx in range(5):
            log_module_opened(
                self.history,
                user_id=self.user_id,
                user_email="limit@example.com",
                module_id=f"m-{idx}",
                module_title=f"Module {idx}",
            )
        result = list_learning_history(
            self.history,
            user_id=self.user_id,
            user_email="limit@example.com",
            limit=3,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["data"]["history"]), 3)


if __name__ == "__main__":
    unittest.main()
