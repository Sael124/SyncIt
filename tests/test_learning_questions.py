import unittest
from typing import List

from app import create_app
from bson import ObjectId

from tests.fake_collection import (
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuestionsCollection,
    FakeUsersCollection,
)


def _login_student(client, coll: FakeUsersCollection, email: str = "quizstu@example.com") -> None:
    client.post(
        "/api/users",
        json={
            "userName": "quizstu",
            "email": email,
            "password": "StrongPass123",
        },
    )
    client.post("/api/session/login", json={"email": email, "password": "StrongPass123"})


def _seed_devops_question(qcoll: FakeLearningQuestionsCollection) -> str:
    oid = ObjectId()
    qcoll._docs.append(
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
            "feedbackCorrect": "Nice.",
            "feedbackIncorrect": "Try again.",
        }
    )
    return str(oid)


class LearningQuestionsApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.questions = FakeLearningQuestionsCollection()
        self.attempts = FakeLearningQuestionAttemptsCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_questions_collection=self.questions,
            learning_question_attempts_collection=self.attempts,
        )
        self.client = self.app.test_client()

    def test_questions_requires_login(self):
        res = self.client.get("/api/student/modules/devops-intro/questions")
        self.assertEqual(res.status_code, 401)

    def test_questions_forbidden_for_admin(self):
        from user_service import hash_password

        self.users.insert_one(
            {
                "userName": "qadmin",
                "email": "qadmin@example.com",
                "passwordHash": hash_password("QAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "qadmin@example.com", "password": "QAdmin999!"},
        )
        res = self.client.get("/api/student/modules/devops-intro/questions")
        self.assertEqual(res.status_code, 403)

    def test_fetch_devops_questions_auto_seeds_when_collection_empty(self):
        """First GET seeds built-in devops-intro rows so the UI always has questions to show."""
        _login_student(self.client, self.users)
        self.assertEqual(len(self.questions._docs), 0)
        res = self.client.get("/api/student/modules/devops-intro/questions")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        qs = body.get("questions") or []
        self.assertEqual(len(qs), 3)
        self.assertTrue(all("prompt" in q for q in qs))
        self.assertGreater(len(self.questions._docs), 0)

    def test_fetch_questions_omits_correct_answer(self):
        _login_student(self.client, self.users)
        qid = _seed_devops_question(self.questions)
        res = self.client.get("/api/student/modules/devops-intro/questions")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body.get("moduleId"), "devops-intro")
        qs: List[dict] = body.get("questions") or []
        self.assertEqual(len(qs), 1)
        self.assertEqual(qs[0].get("id"), qid)
        self.assertEqual(qs[0].get("prompt"), "Sample?")
        self.assertNotIn("correctOptionId", qs[0])
        opts = qs[0].get("options") or []
        self.assertEqual(len(opts), 2)
        ids = {o["id"] for o in opts}
        self.assertEqual(ids, {"w", "r"})

    def test_submit_answers_returns_feedback_and_persists_attempts(self):
        _login_student(self.client, self.users)
        qid = _seed_devops_question(self.questions)

        res = self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body.get("moduleId"), "devops-intro")
        summary = body.get("summary") or {}
        self.assertEqual(summary.get("correct"), 1)
        self.assertEqual(summary.get("graded"), 1)
        self.assertEqual(summary.get("totalInModule"), 1)
        results = body.get("results") or []
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].get("correct"))
        self.assertEqual(results[0].get("feedback"), "Nice.")

        self.assertEqual(len(self.attempts._docs), 1)
        att = self.attempts._docs[0]
        self.assertTrue(att.get("correct"))
        self.assertEqual(att.get("selectedOptionId"), "r")
        self.assertEqual(att.get("moduleId"), "devops-intro")
        self.assertEqual(att.get("userEmail"), "quizstu@example.com")
        
    def test_submit_wrong_answer_feedback_includes_suggestion(self):
        _login_student(self.client, self.users)
        qid = _seed_devops_question(self.questions)

        res = self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "w"}]},
        )

        self.assertEqual(res.status_code, 200)
        results = res.get_json().get("results") or []

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].get("correct"))

        feedback = results[0].get("feedback") or ""
        self.assertIn("Try again.", feedback)
        self.assertIn("Suggestion:", feedback)
        self.assertIn("Sample?", feedback)

    def test_submit_rejects_empty_answers(self):
        _login_student(self.client, self.users)
        _seed_devops_question(self.questions)
        res = self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": []},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("empty", res.get_json().get("error", "").lower())

    def test_submit_unknown_question_id(self):
        _login_student(self.client, self.users)
        _seed_devops_question(self.questions)
        bad_id = str(ObjectId())
        res = self.client.post(
            "/api/student/modules/devops-intro/answers",
            json={"answers": [{"questionId": bad_id, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 200)
        results = res.get_json().get("results") or []
        self.assertFalse(results[0].get("correct"))
        self.assertIn("not found", results[0].get("feedback", "").lower())


if __name__ == "__main__":
    unittest.main()
