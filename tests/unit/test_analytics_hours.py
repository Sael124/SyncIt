"""Unit tests for estimated hours per module."""

import unittest
from datetime import datetime, timedelta, timezone

from bson import ObjectId

from app_core.learning.analytics_hours import attach_hours_to_progress
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from tests.fake_collection import (
    FakeLearningHistoryCollection,
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
)


class AnalyticsHoursTests(unittest.TestCase):
    def test_estimates_from_progress_when_no_history(self):
        progress = {
            "overallProgressPercent": 10,
            "modulesStarted": 1,
            "lessonsCompleted": 2,
            "byModule": [
                {
                    "moduleId": "git-collab",
                    "title": "Git collaboration",
                    "sectionsSeenCount": 2,
                    "sectionsCompletedCount": 1,
                    "completionPercent": 40,
                }
            ],
        }
        attach_hours_to_progress(progress, [], history_collection=None, user_id=ObjectId())
        row = progress["byModule"][0]
        self.assertGreater(row["hoursSpent"], 0)
        self.assertGreater(progress["hoursTotal"], 0)
        self.assertEqual(len(progress["hoursByModule"]), 1)

    def test_uses_history_gaps_when_available(self):
        uid = ObjectId()
        now = datetime.now(timezone.utc)
        history = FakeLearningHistoryCollection()
        history.insert_one(
            {
                "userId": uid,
                "userEmail": "s@example.com",
                "eventType": "section.viewed",
                "moduleId": "devops-intro",
                "title": "Viewed a",
                "occurredAt": now - timedelta(minutes=30),
            }
        )
        history.insert_one(
            {
                "userId": uid,
                "userEmail": "s@example.com",
                "eventType": "section.viewed",
                "moduleId": "devops-intro",
                "title": "Viewed b",
                "occurredAt": now - timedelta(minutes=10),
            }
        )
        progress = {
            "byModule": [
                {
                    "moduleId": "devops-intro",
                    "title": "DevOps intro",
                    "sectionsSeenCount": 2,
                    "sectionsCompletedCount": 0,
                    "completionPercent": 20,
                }
            ],
        }
        attach_hours_to_progress(progress, [], history_collection=history, user_id=uid)
        hours = progress["byModule"][0]["hoursSpent"]
        self.assertGreaterEqual(hours, 0.3)


if __name__ == "__main__":
    unittest.main()
