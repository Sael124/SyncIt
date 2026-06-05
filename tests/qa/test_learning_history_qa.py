"""
QA — learning history accuracy and completeness (BSPMT3-102).

Verifies that learner activities are logged completely, stored correctly,
returned accurately by the API, and isolated per student.
"""

import unittest
from datetime import datetime
from typing import Any, Dict, List

from app import create_app
from bson import ObjectId
from app_core.learning.history_schema import LEARNING_HISTORY_EVENT_TYPES
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from tests.fake_collection import (
    FakeLearningHistoryCollection,
    FakeLearningModulesCollection,
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuestionsCollection,
    FakeLearningQuizResultsCollection,
    FakeUsersCollection,
)
from tests.learning_test_helpers import open_module, unlock_module_quiz_phases
from tests.unit.test_learning_progress import FakeLearningProgressCollection


class LearningHistoryQaTests(unittest.TestCase):
    """QA-focused coverage for learning history accuracy and completeness."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.history = FakeLearningHistoryCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.questions = FakeLearningQuestionsCollection()
        self.progress = FakeLearningProgressCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_questions_collection=self.questions,
            learning_question_attempts_collection=FakeLearningQuestionAttemptsCollection(),
            learning_quiz_results_collection=FakeLearningQuizResultsCollection(),
            learning_progress_collection=self.progress,
            learning_history_collection=self.history,
        )
        self.client = self.app.test_client()

    def _register_and_login(self, email: str, user_name: str) -> None:
        self.client.post(
            "/api/users",
            json={"userName": user_name, "email": email, "password": "StrongPass123"},
        )
        self.client.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
        user = self.users.find_one({"email": email.strip().lower()})
        if user:
            self.users.update_one(
                {"_id": user["_id"]},
                {"$set": {"enrolledModules": ["devops-intro", "git-collab", "cicd-lab"]}},
            )

    def _db_rows_for_email(self, email: str) -> List[Dict[str, Any]]:
        target = email.strip().lower()
        return [row for row in self.history._docs if (row.get("userEmail") or "").lower() == target]

    def _seed_quiz_question(self) -> str:
        oid = ObjectId()
        self.questions._docs.append(
            {
                "_id": oid,
                "moduleId": "devops-intro",
                "order": 0,
                "prompt": "QA sample question?",
                "type": "single_choice",
                "options": [
                    {"id": "w", "label": "Wrong"},
                    {"id": "r", "label": "Right"},
                ],
                "correctOptionId": "r",
                "feedbackCorrect": "Correct.",
                "feedbackIncorrect": "Try again.",
            }
        )
        return str(oid)

    def _perform_full_learning_session(self, email: str = "histqa@example.com", user_name: str = "histqa") -> None:
        self._register_and_login(email, user_name)
        user = self.users.find_one({"email": email.strip().lower()}) or {}
        unlock_module_quiz_phases(
            progress_collection=self.progress,
            modules_collection=self.modules,
            questions_collection=self.questions,
            user_id=user.get("_id"),
        )
        open_module(self.client, "devops-intro")
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        open_module(self.client, "git-collab")
        qid = self._seed_quiz_question()
        self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )

    def test_complete_journey_records_all_major_event_types(self):
        """Completeness: module open, section view, and quiz submit all produce history rows."""
        self._perform_full_learning_session()
        types = {row.get("eventType") for row in self._db_rows_for_email("histqa@example.com")}
        self.assertIn("module.opened", types)
        self.assertIn("section.viewed", types)
        self.assertIn("quiz.submitted", types)
        for event in types:
            self.assertIn(event, LEARNING_HISTORY_EVENT_TYPES)

    def test_history_api_matches_database_records(self):
        """Accuracy: API payload reflects stored events for the signed-in student."""
        self._perform_full_learning_session(email="histqa2@example.com", user_name="histqa2")
        stored = self._db_rows_for_email("histqa2@example.com")
        self.assertGreaterEqual(len(stored), 3)

        api_res = self.client.get("/api/student/learning-history")
        self.assertEqual(api_res.status_code, 200)
        api_rows = (api_res.get_json() or {}).get("history") or []
        self.assertEqual(len(api_rows), len(stored))

        stored_types = [row.get("eventType") for row in sorted(stored, key=lambda r: r.get("title") or "")]
        api_types = [row.get("eventType") for row in sorted(api_rows, key=lambda r: r.get("title") or "")]
        self.assertEqual(api_types, stored_types)

        for stored_row, api_row in zip(
            sorted(stored, key=lambda r: str(r.get("occurredAt")), reverse=True),
            api_rows,
        ):
            self.assertEqual(api_row.get("title"), stored_row.get("title"))
            self.assertEqual(api_row.get("moduleId"), stored_row.get("moduleId"))

    def test_home_api_history_matches_learning_history_endpoint(self):
        """Completeness: student home exposes the same history list as the dedicated endpoint."""
        self._perform_full_learning_session(email="histqa3@example.com", user_name="histqa3")
        dedicated = (self.client.get("/api/student/learning-history").get_json() or {}).get("history") or []
        home = (self.client.get("/api/student/home").get_json() or {}).get("history") or []
        self.assertEqual(home, dedicated)
        self.assertGreaterEqual(len(home), 3)

    def test_history_sorted_newest_first(self):
        """Accuracy: API returns events in reverse chronological order."""
        self._perform_full_learning_session(email="histqa4@example.com", user_name="histqa4")
        rows = (self.client.get("/api/student/learning-history").get_json() or {}).get("history") or []
        self.assertGreaterEqual(len(rows), 2)
        timestamps = []
        for row in rows:
            at = row.get("at") or ""
            self.assertTrue(at.endswith("Z") or "T" in at)
            normalized = at.replace("Z", "+00:00")
            timestamps.append(datetime.fromisoformat(normalized))
        self.assertEqual(timestamps, sorted(timestamps, reverse=True))

    def test_students_do_not_see_each_others_history(self):
        """Accuracy: history is scoped to the authenticated learner only."""
        self._perform_full_learning_session(email="histqaA@example.com", user_name="histqaA")
        count_a = len(self._db_rows_for_email("histqaA@example.com"))
        self.assertGreaterEqual(count_a, 3)

        self._register_and_login("histqaB@example.com", "histqaB")
        open_module(self.client, "devops-intro")
        rows_b = (self.client.get("/api/student/learning-history").get_json() or {}).get("history") or []
        self.assertEqual(len(rows_b), 1)
        self.assertEqual(rows_b[0].get("eventType"), "module.opened")

        self._register_and_login("histqaA@example.com", "histqaA")
        rows_a = (self.client.get("/api/student/learning-history").get_json() or {}).get("history") or []
        self.assertEqual(len(rows_a), count_a)

    def test_api_limit_controls_number_of_rows_returned(self):
        """Completeness: limit query parameter caps API results."""
        self._perform_full_learning_session(email="histqa5@example.com", user_name="histqa5")
        full = (self.client.get("/api/student/learning-history").get_json() or {}).get("history") or []
        capped = (self.client.get("/api/student/learning-history?limit=2").get_json() or {}).get("history") or []
        self.assertGreaterEqual(len(full), 3)
        self.assertEqual(len(capped), 2)

    def test_each_api_row_has_required_display_fields(self):
        """Accuracy: dashboard-ready fields are present on every history item."""
        self._perform_full_learning_session(email="histqa6@example.com", user_name="histqa6")
        rows = (self.client.get("/api/student/learning-history").get_json() or {}).get("history") or []
        self.assertGreaterEqual(len(rows), 1)
        for row in rows:
            self.assertTrue((row.get("title") or "").strip())
            self.assertTrue((row.get("at") or "").strip())
            self.assertTrue((row.get("eventType") or "").strip())

    def test_module_open_entry_identifies_module_accurately(self):
        """Accuracy: module.opened rows reference the module the student opened."""
        self._register_and_login("histqa7@example.com", "histqa7")
        open_module(self.client, "git-collab")
        rows = self._db_rows_for_email("histqa7@example.com")
        opened = [r for r in rows if r.get("eventType") == "module.opened"]
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0].get("moduleId"), "git-collab")
        self.assertIn("Git", opened[0].get("title"))

    def test_quiz_submission_history_includes_score_detail(self):
        """Accuracy: quiz.submitted rows capture score information for the learner."""
        self._register_and_login("histqa8@example.com", "histqa8")
        user = self.users.find_one({"email": "histqa8@example.com"}) or {}
        unlock_module_quiz_phases(
            progress_collection=self.progress,
            modules_collection=self.modules,
            questions_collection=self.questions,
            user_id=user.get("_id"),
        )
        qid = self._seed_quiz_question()
        self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        rows = self._db_rows_for_email("histqa8@example.com")
        quiz_rows = [r for r in rows if r.get("eventType") == "quiz.submitted"]
        self.assertEqual(len(quiz_rows), 1)
        self.assertEqual(quiz_rows[0].get("moduleId"), "devops-intro")
        self.assertIn("Score", quiz_rows[0].get("detail") or "")
        self.assertIn("scorePercent", quiz_rows[0].get("metadata") or {})


if __name__ == "__main__":
    unittest.main()
