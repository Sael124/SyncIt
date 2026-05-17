"""Admin/lecturer APIs for per-student progress and quiz results."""

import unittest
from datetime import datetime, timezone

from bson import ObjectId

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.questions_service import evaluate_submission
from app_core.user_service import hash_password
from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuestionsCollection,
    FakeLearningQuizResultsCollection,
    FakeUsersCollection,
)


class AdminStudentAnalyticsApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.progress = FakeLearningProgressCollection()
        self.questions = FakeLearningQuestionsCollection()
        self.attempts = FakeLearningQuestionAttemptsCollection()
        self.quiz_results = FakeLearningQuizResultsCollection()
        self.admin_id = self.users.insert_one(
            {
                "userName": "staff1",
                "email": "staff1@example.com",
                "passwordHash": hash_password("AdminPass123!"),
                "role": "admin",
            }
        ).inserted_id
        self.student_id = self.users.insert_one(
            {
                "userName": "learner1",
                "email": "learner1@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        ).inserted_id
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_progress_collection=self.progress,
            learning_questions_collection=self.questions,
            learning_question_attempts_collection=self.attempts,
            learning_quiz_results_collection=self.quiz_results,
        )
        self.client = self.app.test_client()
        self.client.post(
            "/api/session/login",
            json={"email": "staff1@example.com", "password": "AdminPass123!"},
        )

    def test_analytics_requires_auth(self):
        self.client.post("/api/session/logout")
        res = self.client.get(f"/api/admin/students/{self.student_id}/analytics")
        self.assertEqual(res.status_code, 401)

    def test_analytics_forbidden_for_student(self):
        self.client.post("/api/session/logout")
        self.client.post(
            "/api/session/login",
            json={"email": "learner1@example.com", "password": "StrongPass123"},
        )
        res = self.client.get(f"/api/admin/students/{self.student_id}/analytics")
        self.assertEqual(res.status_code, 403)

    def test_analytics_returns_progress_and_quiz_results(self):
        self.progress.docs.append(
            {
                "userId": self.student_id,
                "moduleId": "devops-intro",
                "sectionIdsCompleted": ["devops-overview"],
                "sectionIdsSeen": ["devops-overview"],
                "lastSectionId": "devops-overview",
                "updatedAt": datetime.now(timezone.utc),
            }
        )
        self.quiz_results.insert_one(
            {
                "userEmail": "learner1@example.com",
                "moduleId": "devops-intro",
                "submittedAt": datetime.now(timezone.utc),
                "graded": 2,
                "correct": 1,
                "incorrect": 1,
                "scorePercent": 50,
                "totalInModule": 6,
                "answerCount": 2,
            }
        )
        res = self.client.get(f"/api/admin/students/{self.student_id}/analytics")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json() or {}
        self.assertEqual(body["student"]["email"], "learner1@example.com")
        self.assertEqual(body["student"]["userName"], "learner1")
        self.assertIn("progress", body)
        self.assertEqual(body["progress"]["modulesStarted"], 1)
        self.assertEqual(len(body["quizResults"]), 1)
        self.assertEqual(body["quizResults"][0]["scorePercent"], 50)

    def test_analytics_rejects_admin_target(self):
        res = self.client.get(f"/api/admin/students/{self.admin_id}/analytics")
        self.assertEqual(res.status_code, 400)
        self.assertIn("student", (res.get_json() or {}).get("error", "").lower())

    def test_analytics_user_not_found(self):
        res = self.client.get(f"/api/admin/students/{ObjectId()}/analytics")
        self.assertEqual(res.status_code, 404)
        self.assertIn("not found", (res.get_json() or {}).get("error", "").lower())

    def test_analytics_invalid_user_id(self):
        res = self.client.get("/api/admin/students/not-an-id/analytics")
        self.assertEqual(res.status_code, 400)

    def test_quiz_detail_requires_auth(self):
        self.client.post("/api/session/logout")
        res = self.client.get(
            f"/api/admin/students/{self.student_id}/quiz-results/{ObjectId()}"
        )
        self.assertEqual(res.status_code, 401)

    def test_quiz_detail_not_found(self):
        res = self.client.get(
            f"/api/admin/students/{self.student_id}/quiz-results/{ObjectId()}"
        )
        self.assertEqual(res.status_code, 404)

    def test_lecturer_can_access_student_analytics(self):
        self.client.post("/api/session/logout")
        self.users.insert_one(
            {
                "userName": "lecturer1",
                "email": "lecturer1@example.com",
                "passwordHash": hash_password("LecturerPass123!"),
                "role": "lecturer",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "lecturer1@example.com", "password": "LecturerPass123!"},
        )
        res = self.client.get(f"/api/admin/students/{self.student_id}/analytics")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json() or {}
        self.assertEqual(body["student"]["email"], "learner1@example.com")

    def test_dashboard_admin_includes_student_analytics_ui(self):
        res = self.client.get("/dashboard/admin")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("student-detail-dialog", html)
        self.assertIn("syncit-admin-student-name-btn", html)
        self.assertIn("/api/admin/students/", html)

    def test_quiz_detail_for_student_submission(self):
        from app_core.learning.questions_defaults import seed_builtin_questions_if_empty

        seed_builtin_questions_if_empty(self.questions, "devops-intro")
        self.client.post("/api/session/logout")
        self.client.post(
            "/api/session/login",
            json={"email": "learner1@example.com", "password": "StrongPass123"},
        )
        qs = list(self.questions.find({"moduleId": "devops-intro"}))
        answers = []
        for q in qs:
            opts = q.get("options") or []
            if opts:
                answers.append(
                    {
                        "questionId": str(q["_id"]),
                        "selectedOptionId": str(opts[0].get("optionId", "")),
                    }
                )
        result = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="learner1@example.com",
            module_id="devops-intro",
            payload={"answers": answers[:2]},
            progress_collection=self.progress,
            user_id=self.student_id,
            modules_collection=self.modules,
        )
        self.assertTrue(result["ok"])
        sid = (result.get("data") or {}).get("submissionId", "")
        self.assertTrue(sid)

        self.client.post("/api/session/logout")
        self.client.post(
            "/api/session/login",
            json={"email": "staff1@example.com", "password": "AdminPass123!"},
        )
        detail = self.client.get(
            f"/api/admin/students/{self.student_id}/quiz-results/{sid}"
        )
        self.assertEqual(detail.status_code, 200)
        payload = detail.get_json() or {}
        self.assertEqual(payload["summary"]["submissionId"], sid)
        self.assertTrue(len(payload.get("attempts") or []) >= 1)


if __name__ == "__main__":
    unittest.main()
