"""Unit tests for app_core.learning.admin_analytics_service."""

import unittest
from datetime import datetime, timezone

from bson import ObjectId

from app_core.learning.admin_analytics_service import (
    get_student_analytics_for_admin,
    get_student_quiz_result_for_admin,
)
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.user_service import hash_password
from tests.fake_collection import (
    FakeLearningHistoryCollection,
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuizResultsCollection,
    FakeUsersCollection,
)


class AdminAnalyticsServiceTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.progress = FakeLearningProgressCollection()
        self.quiz_results = FakeLearningQuizResultsCollection()
        self.attempts = FakeLearningQuestionAttemptsCollection()
        self.student_id = self.users.insert_one(
            {
                "userName": "svcstu",
                "email": "svcstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        ).inserted_id
        self.users.insert_one(
            {
                "userName": "svcadm",
                "email": "svcadm@example.com",
                "passwordHash": hash_password("AdminPass123!"),
                "role": "admin",
            }
        )

    def test_get_student_analytics_aggregates_progress_and_quizzes(self):
        self.progress.docs.append(
            {
                "userId": self.student_id,
                "moduleId": "git-collab",
                "sectionIdsCompleted": ["git-basics"],
                "sectionIdsSeen": ["git-basics"],
                "lastSectionId": "git-basics",
                "updatedAt": datetime.now(timezone.utc),
            }
        )
        self.quiz_results.insert_one(
            {
                "userEmail": "svcstu@example.com",
                "moduleId": "git-collab",
                "submittedAt": datetime.now(timezone.utc),
                "graded": 3,
                "correct": 2,
                "incorrect": 1,
                "scorePercent": 67,
                "totalInModule": 6,
                "answerCount": 3,
            }
        )
        result = get_student_analytics_for_admin(
            self.users,
            user_id=str(self.student_id),
            progress_collection=self.progress,
            modules_collection=self.modules,
            quiz_results_collection=self.quiz_results,
        )
        self.assertTrue(result["ok"])
        data = result["data"]
        self.assertEqual(data["student"]["userName"], "svcstu")
        self.assertEqual(data["progress"]["modulesStarted"], 1)
        self.assertEqual(len(data["quizResults"]), 1)
        self.assertEqual(data["quizResults"][0]["scorePercent"], 67)
        self.assertIn("hoursTotal", data["progress"])
        self.assertGreater(data["progress"]["hoursTotal"], 0)
        self.assertEqual(data["stats"]["hoursTotal"], data["progress"]["hoursTotal"])

    def test_get_student_analytics_includes_hours_by_module(self):
        self.progress.docs.append(
            {
                "userId": self.student_id,
                "moduleId": "devops-intro",
                "sectionIdsCompleted": ["devops-overview"],
                "sectionIdsSeen": ["devops-overview", "devops-pipeline"],
                "lastSectionId": "devops-pipeline",
                "updatedAt": datetime.now(timezone.utc),
            }
        )
        result = get_student_analytics_for_admin(
            self.users,
            user_id=str(self.student_id),
            progress_collection=self.progress,
            modules_collection=self.modules,
            quiz_results_collection=self.quiz_results,
            history_collection=FakeLearningHistoryCollection(),
        )
        self.assertTrue(result["ok"])
        hours_rows = result["data"]["progress"].get("hoursByModule") or []
        self.assertTrue(any(r.get("moduleId") == "devops-intro" for r in hours_rows))

    def test_get_student_analytics_rejects_staff_account(self):
        admin = self.users.find_one({"email": "svcadm@example.com"})
        result = get_student_analytics_for_admin(
            self.users,
            user_id=str(admin["_id"]),
            progress_collection=self.progress,
            modules_collection=self.modules,
            quiz_results_collection=self.quiz_results,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)

    def test_get_student_analytics_user_not_found(self):
        result = get_student_analytics_for_admin(
            self.users,
            user_id=str(ObjectId()),
            progress_collection=self.progress,
            modules_collection=self.modules,
            quiz_results_collection=self.quiz_results,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 404)

    def test_get_student_quiz_result_not_found(self):
        result = get_student_quiz_result_for_admin(
            self.users,
            user_id=str(self.student_id),
            submission_id=str(ObjectId()),
            quiz_results_collection=self.quiz_results,
            attempts_collection=self.attempts,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 404)


if __name__ == "__main__":
    unittest.main()
