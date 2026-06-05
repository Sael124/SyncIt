import unittest

from app import create_app
from bson import ObjectId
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


class LearningHistoryLoggingTests(unittest.TestCase):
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

    def _login(self, email: str = "histlog@example.com", user_name: str = "histlog"):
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

    def test_module_open_logs_history(self):
        self._login()
        res = open_module(self.client, "devops-intro")
        self.assertEqual(res.status_code, 200)
        types = [row["eventType"] for row in self.history._docs]
        self.assertIn("module.opened", types)

    def test_progress_post_logs_section_viewed(self):
        self._login(email="histlog2@example.com", user_name="histlog2")
        res = self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        self.assertEqual(res.status_code, 200)
        types = [row["eventType"] for row in self.history._docs]
        self.assertIn("section.viewed", types)

    def test_learning_history_api_returns_logged_events(self):
        self._login(email="histapi@example.com", user_name="histapi")
        open_module(self.client, "devops-intro")
        res = self.client.get("/api/student/learning-history")
        self.assertEqual(res.status_code, 200)
        rows = (res.get_json() or {}).get("history") or []
        self.assertGreaterEqual(len(rows), 1)
        self.assertTrue(any(row.get("title") for row in rows))

    def test_student_home_includes_learning_history(self):
        self._login(email="histhome@example.com", user_name="histhome")
        open_module(self.client, "devops-intro")
        home = self.client.get("/api/student/home")
        self.assertEqual(home.status_code, 200)
        history = (home.get_json() or {}).get("history") or []
        self.assertGreaterEqual(len(history), 1)

    def test_quiz_submit_logs_history(self):
        self._login(email="histlog3@example.com", user_name="histlog3")
        user = self.users.find_one({"email": "histlog3@example.com"}) or {}
        unlock_module_quiz_phases(
            progress_collection=self.progress,
            modules_collection=self.modules,
            questions_collection=self.questions,
            user_id=user.get("_id"),
        )
        oid = ObjectId()
        qid = str(oid)
        self.questions._docs.append(
            {
                "_id": oid,
                "moduleId": "devops-intro",
                "order": 0,
                "prompt": "Sample?",
                "type": "single_choice",
                "options": [
                    {"id": "w", "label": "Wrong"},
                    {"id": "r", "label": "Right"},
                ],
                "correctOptionId": "r",
            }
        )
        res = self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 200)
        types = [row["eventType"] for row in self.history._docs]
        self.assertIn("quiz.submitted", types)


if __name__ == "__main__":
    unittest.main()
