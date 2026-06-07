import unittest
from typing import List

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.questions_service import (
    list_questions_for_admin,
    replace_questions_for_module,
)
from app_core.learning.questions_defaults import BUILTIN_QUESTIONS_BY_MODULE
from bson import ObjectId
from tests.learning_test_helpers import complete_all_module_lessons, unlock_module_quiz_phases
from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuestionsCollection,
    FakeLearningQuizResultsCollection,
    FakeUsersCollection,
)


def _login_student(client, coll: FakeUsersCollection, email: str = "quizstu@example.com") -> dict:
    client.post(
        "/api/users",
        json={
            "userName": "quizstu",
            "email": email,
            "password": "StrongPass123",
        },
    )
    client.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
    return coll.find_one({"email": email}) or {}


def _seed_isolated_quiz_module(modules: FakeLearningModulesCollection) -> str:
    module_id = "quiz-api-isolated"
    if not any(m.get("moduleId") == module_id for m in modules._docs):
        modules._docs.append(
            {
                "moduleId": module_id,
                "title": "Quiz API Isolated",
                "description": "Single-question module for API tests.",
                "status": "active",
                "order": 99,
                "isPublished": True,
                "sections": [
                    {
                        "sectionId": "only-lesson",
                        "title": "Only lesson",
                        "content": "Test content.",
                        "order": 0,
                    }
                ],
            }
        )
    return module_id


def _seed_devops_question(
    qcoll: FakeLearningQuestionsCollection,
    *,
    module_id: str = "devops-intro",
    section_id: str = "",
) -> str:
    oid = ObjectId()
    row = {
        "_id": oid,
        "moduleId": module_id,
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
        "questionRole": "quiz",
    }
    if section_id:
        row["sectionId"] = section_id
    qcoll._docs.append(row)
    return str(oid)


def _seed_isolated_question(
    qcoll: FakeLearningQuestionsCollection,
    modules: FakeLearningModulesCollection,
) -> tuple[str, str]:
    module_id = _seed_isolated_quiz_module(modules)
    qid = _seed_devops_question(
        qcoll,
        module_id=module_id,
        section_id="only-lesson",
    )
    return module_id, qid


class LearningQuestionsApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.progress = FakeLearningProgressCollection()
        self.questions = FakeLearningQuestionsCollection()
        self.attempts = FakeLearningQuestionAttemptsCollection()
        self.quiz_results = FakeLearningQuizResultsCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_progress_collection=self.progress,
            learning_questions_collection=self.questions,
            learning_question_attempts_collection=self.attempts,
            learning_quiz_results_collection=self.quiz_results,
        )
        self.client = self.app.test_client()

    def test_questions_requires_login(self):
        res = self.client.get("/api/student/modules/devops-intro/questions")
        self.assertEqual(res.status_code, 401)

    def test_questions_forbidden_for_admin(self):
        from app_core.user_service import hash_password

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
        self.assertEqual(len(qs), len(BUILTIN_QUESTIONS_BY_MODULE["devops-intro"]))
        self.assertTrue(all("prompt" in q for q in qs))
        self.assertGreater(len(self.questions._docs), 0)

    def test_fetch_questions_omits_correct_answer(self):
        _login_student(self.client, self.users)
        module_id, qid = _seed_isolated_question(self.questions, self.modules)
        res = self.client.get(f"/api/student/modules/{module_id}/questions")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body.get("moduleId"), module_id)
        qs: List[dict] = body.get("questions") or []
        self.assertEqual(len(qs), 1)
        self.assertEqual(qs[0].get("id"), qid)
        self.assertEqual(qs[0].get("prompt"), "Sample?")
        self.assertNotIn("correctOptionId", qs[0])
        opts = qs[0].get("options") or []
        self.assertEqual(len(opts), 2)
        ids = {o["id"] for o in opts}
        self.assertEqual(ids, {"w", "r"})

    def _unlock_lessons(self, email: str = "quizstu@example.com", module_id: str = "devops-intro") -> None:
        user = self.users.find_one({"email": email}) or {}
        complete_all_module_lessons(
            progress_collection=self.progress,
            modules_collection=self.modules,
            user_id=user.get("_id"),
            module_id=module_id,
        )

    def _unlock_full_phases(
        self,
        email: str = "quizstu@example.com",
        module_id: str = "devops-intro",
    ) -> None:
        user = self.users.find_one({"email": email}) or {}
        unlock_module_quiz_phases(
            progress_collection=self.progress,
            modules_collection=self.modules,
            questions_collection=self.questions,
            user_id=user.get("_id"),
            module_id=module_id,
        )

    def test_submit_answers_returns_feedback_and_persists_attempts(self):
        _login_student(self.client, self.users)
        module_id, qid = _seed_isolated_question(self.questions, self.modules)
        self._unlock_lessons(module_id=module_id)

        res = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body.get("moduleId"), module_id)
        self.assertIn("submissionId", body)
        summary = body.get("summary") or {}
        self.assertEqual(summary.get("correct"), 1)
        self.assertEqual(summary.get("graded"), 1)
        self.assertEqual(summary.get("incorrect"), 0)
        self.assertEqual(summary.get("scorePercent"), 100)
        self.assertEqual(summary.get("totalInModule"), 1)
        results = body.get("results") or []
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].get("correct"))
        self.assertEqual(results[0].get("feedback"), "Nice.")

        self.assertEqual(len(self.attempts._docs), 1)
        att = self.attempts._docs[0]
        self.assertTrue(att.get("correct"))
        self.assertEqual(att.get("selectedOptionId"), "r")
        self.assertEqual(att.get("moduleId"), module_id)
        self.assertEqual(att.get("userEmail"), "quizstu@example.com")
        
    def test_submit_wrong_answer_feedback_includes_suggestion(self):
        _login_student(self.client, self.users)
        module_id, qid = _seed_isolated_question(self.questions, self.modules)
        self._unlock_lessons(module_id=module_id)

        res = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "w"}]},
        )

        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        results = body.get("results") or []
        self.assertFalse(results[0].get("correct"))
        feedback = results[0].get("feedback") or ""
        self.assertIn("Try again.", feedback)
        self.assertIn("Suggestion:", feedback)
        self.assertIn("Sample?", feedback)

    def test_submit_rejects_empty_answers(self):
        _login_student(self.client, self.users)
        module_id, _qid = _seed_isolated_question(self.questions, self.modules)
        self._unlock_lessons(module_id=module_id)
        res = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": []},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("empty", res.get_json().get("error", "").lower())

    def test_submit_unknown_question_id(self):
        _login_student(self.client, self.users)
        module_id, _qid = _seed_isolated_question(self.questions, self.modules)
        self._unlock_lessons(module_id=module_id)
        bad_id = str(ObjectId())
        res = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": [{"questionId": bad_id, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 200)
        results = res.get_json().get("results") or []
        self.assertFalse(results[0].get("correct"))
        self.assertIn("not found", results[0].get("feedback", "").lower())

    def test_submit_answers_creates_learning_progress_for_quiz_first_path(self):
        _login_student(self.client, self.users)
        module_id, qid = _seed_isolated_question(self.questions, self.modules)
        self.assertEqual(len(self.progress.docs), 0)

        res = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 403)

        self._unlock_lessons(module_id=module_id)
        self.assertEqual(len(self.progress.docs), 1)

        res = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(self.progress.docs), 1)
        row = self.progress.docs[0]
        self.assertEqual(row.get("moduleId"), module_id)
        self.assertEqual(row.get("lastQuizScorePercent"), 100)
        self.assertIsNotNone(row.get("lastQuizSubmittedAt"))

    def test_get_quiz_results_list_requires_login(self):
        res = self.client.get("/api/student/quiz-results")
        self.assertEqual(res.status_code, 401)

    def test_get_quiz_results_list_and_detail(self):
        _login_student(self.client, self.users)
        module_id, qid = _seed_isolated_question(self.questions, self.modules)
        self._unlock_lessons(module_id=module_id)
        list_empty = self.client.get("/api/student/quiz-results")
        self.assertEqual(list_empty.status_code, 200)
        self.assertEqual((list_empty.get_json() or {}).get("results"), [])

        sub = self.client.post(
            f"/api/student/modules/{module_id}/answers",
            json={"answers": [{"questionId": qid, "selectedOptionId": "r"}]},
        )
        self.assertEqual(sub.status_code, 200)
        sid = sub.get_json().get("submissionId")
        self.assertTrue(sid)

        listed = self.client.get("/api/student/quiz-results")
        self.assertEqual(listed.status_code, 200)
        body = listed.get_json() or {}
        results = body.get("results") or []
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].get("submissionId"), sid)
        self.assertEqual(results[0].get("moduleId"), module_id)
        self.assertEqual(results[0].get("scorePercent"), 100)

        filtered = self.client.get(f"/api/student/quiz-results?module_id={module_id}")
        self.assertEqual(len((filtered.get_json() or {}).get("results") or []), 1)
        other_mod = self.client.get("/api/student/quiz-results?module_id=other-module")
        self.assertEqual((other_mod.get_json() or {}).get("results"), [])

        detail = self.client.get(f"/api/student/quiz-results/{sid}")
        self.assertEqual(detail.status_code, 200)
        djson = detail.get_json() or {}
        summ = djson.get("summary") or {}
        self.assertEqual(summ.get("submissionId"), sid)
        self.assertEqual(summ.get("correct"), 1)
        attempts = djson.get("attempts") or []
        self.assertEqual(len(attempts), 1)
        self.assertTrue(attempts[0].get("correct"))
        self.assertEqual(attempts[0].get("questionId"), qid)

    def test_get_quiz_result_detail_invalid_id(self):
        _login_student(self.client, self.users)
        res = self.client.get("/api/student/quiz-results/not-an-object-id")
        self.assertEqual(res.status_code, 400)

    def test_get_quiz_result_detail_not_found(self):
        _login_student(self.client, self.users)
        res = self.client.get(f"/api/student/quiz-results/{ObjectId()}")
        self.assertEqual(res.status_code, 404)

    def test_get_quiz_results_forbidden_for_admin(self):
        from app_core.user_service import hash_password

        self.users.insert_one(
            {
                "userName": "qradmin",
                "email": "qradmin@example.com",
                "passwordHash": hash_password("QrAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "qradmin@example.com", "password": "QrAdmin999!"},
        )
        res = self.client.get("/api/student/quiz-results")
        self.assertEqual(res.status_code, 403)


class AdminQuestionsServiceTests(unittest.TestCase):
    def setUp(self):
        self.questions = FakeLearningQuestionsCollection()

    def test_replace_and_list_questions_for_admin(self):
        result = replace_questions_for_module(
            self.questions,
            "custom-course",
            {
                "questions": [
                    {
                        "sectionId": "intro",
                        "questionRole": "practice",
                        "prompt": "Practice one?",
                        "type": "single_choice",
                        "options": [
                            {"id": "a", "label": "Yes"},
                            {"id": "b", "label": "No"},
                        ],
                        "correctOptionId": "a",
                        "feedbackCorrect": "Good.",
                        "feedbackIncorrect": "Try again.",
                    },
                    {
                        "sectionId": "intro",
                        "questionRole": "quiz",
                        "prompt": "Quiz one?",
                        "type": "single_choice",
                        "options": [
                            {"id": "a", "label": "Alpha"},
                            {"id": "b", "label": "Beta"},
                        ],
                        "correctOptionId": "b",
                    },
                ]
            },
            valid_section_ids=["intro"],
        )
        self.assertTrue(result["ok"])
        data = result["data"]
        self.assertEqual(data["moduleId"], "custom-course")
        self.assertEqual(len(data["questions"]), 2)
        self.assertEqual(data["questions"][0]["questionRole"], "practice")
        self.assertEqual(data["questions"][1]["correctOptionId"], "b")

        listed = list_questions_for_admin(self.questions, "custom-course")
        self.assertTrue(listed["ok"])
        self.assertEqual(len(listed["data"]["questions"]), 2)

    def test_replace_rejects_invalid_question(self):
        result = replace_questions_for_module(
            self.questions,
            "custom-course",
            {
                "questions": [
                    {
                        "sectionId": "missing-lesson",
                        "questionRole": "practice",
                        "prompt": "Bad link?",
                        "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
                        "correctOptionId": "a",
                    }
                ]
            },
            valid_section_ids=["intro"],
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)


class AdminQuestionsApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.questions = FakeLearningQuestionsCollection()
        self.quiz_results = FakeLearningQuizResultsCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_questions_collection=self.questions,
            learning_quiz_results_collection=self.quiz_results,
        )
        self.client = self.app.test_client()

    def test_admin_module_questions_api(self):
        from app_core.user_service import hash_password

        self.users.insert_one(
            {
                "userName": "qmodadmin",
                "email": "qmodadmin@example.com",
                "passwordHash": hash_password("QModAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "qmodadmin@example.com", "password": "QModAdmin999!"},
        )

        get_res = self.client.get("/api/admin/modules/devops-intro/questions")
        self.assertEqual(get_res.status_code, 200)
        self.assertIn("questions", get_res.get_json() or {})

        put_res = self.client.put(
            "/api/admin/modules/devops-intro/questions",
            json={
                "questions": [
                    {
                        "sectionId": "devops-overview",
                        "questionRole": "practice",
                        "prompt": "What is DevOps?",
                        "type": "single_choice",
                        "options": [
                            {"id": "a", "label": "Culture + automation"},
                            {"id": "b", "label": "A database"},
                        ],
                        "correctOptionId": "a",
                    }
                ]
            },
        )
        self.assertEqual(put_res.status_code, 200)
        body = put_res.get_json() or {}
        self.assertEqual(len(body.get("questions") or []), 1)
        self.assertEqual(body["questions"][0]["prompt"], "What is DevOps?")

    def test_admin_module_questions_requires_auth(self):
        res = self.client.get("/api/admin/modules/devops-intro/questions")
        self.assertEqual(res.status_code, 401)


if __name__ == "__main__":
    unittest.main()
