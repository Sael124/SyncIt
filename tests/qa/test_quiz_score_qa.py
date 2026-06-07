"""
QA: score calculation rules and consistency with list/detail APIs and learner HTML pages.
"""

import unittest

from app import create_app
from bson import ObjectId
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.questions_service import evaluate_submission

from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuestionsCollection,
    FakeLearningQuizResultsCollection,
    FakeUsersCollection,
)
from tests.learning_test_helpers import complete_all_module_lessons, unlock_module_quiz_phases
from tests.unit.test_learning_progress import FakeLearningProgressCollection

SCORE_QA_MODULE = "score-qa-lab"


def _seed_score_qa_module(modules: FakeLearningModulesCollection) -> str:
    if not any(m.get("moduleId") == SCORE_QA_MODULE for m in modules._docs):
        modules._docs.append(
            {
                "moduleId": SCORE_QA_MODULE,
                "title": "Score QA lab",
                "description": "Isolated module for quiz score QA.",
                "status": "active",
                "order": 98,
                "isPublished": True,
                "sections": [
                    {
                        "sectionId": "score-section",
                        "title": "Score section",
                        "content": "Test lesson.",
                        "order": 0,
                    }
                ],
            }
        )
    return SCORE_QA_MODULE


def _seed_two_questions(
    coll: FakeLearningQuestionsCollection,
    *,
    module_id: str = SCORE_QA_MODULE,
    section_id: str = "",
) -> tuple[str, str]:
    """Two graded rows in an isolated module (no built-in backfill)."""
    oid_a = ObjectId()
    oid_b = ObjectId()
    rows = [
        {
            "_id": oid_a,
            "moduleId": module_id,
            "order": 0,
            "prompt": "Q1?",
            "type": "single_choice",
            "questionRole": "quiz",
            "options": [{"id": "a", "label": "A"}, {"id": "x", "label": "X"}],
            "correctOptionId": "a",
            "feedbackCorrect": "ok1",
            "feedbackIncorrect": "bad1",
        },
        {
            "_id": oid_b,
            "moduleId": module_id,
            "order": 1,
            "prompt": "Q2?",
            "type": "single_choice",
            "questionRole": "quiz",
            "options": [{"id": "b", "label": "B"}, {"id": "y", "label": "Y"}],
            "correctOptionId": "b",
            "feedbackCorrect": "ok2",
            "feedbackIncorrect": "bad2",
        },
    ]
    if section_id:
        for row in rows:
            row["sectionId"] = section_id
    coll._docs.extend(rows)
    return str(oid_a), str(oid_b)


def _login_student(client, users: FakeUsersCollection, email: str = "scoreqa@example.com") -> None:
    client.post(
        "/api/users",
        json={
            "userName": "scoreqa",
            "email": email,
            "password": "StrongPass123",
        },
    )
    client.post("/api/session/login", json={"email": email, "password": "StrongPass123"})


class EvaluateSubmissionScoreTests(unittest.TestCase):
    """Direct service tests for `scorePercent`, graded counts, and `answerCount`."""

    def setUp(self):
        self.questions = FakeLearningQuestionsCollection()
        self.attempts = FakeLearningQuestionAttemptsCollection()
        self.quiz_results = FakeLearningQuizResultsCollection()

    def test_all_correct_is_100_percent(self):
        q1, q2 = _seed_two_questions(self.questions)
        out = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="u@example.com",
            module_id=SCORE_QA_MODULE,
            payload={
                "answers": [
                    {"questionId": q1, "selectedOptionId": "a"},
                    {"questionId": q2, "selectedOptionId": "b"},
                ]
            },
        )
        self.assertTrue(out["ok"])
        data = out["data"]
        sm = data["summary"]
        self.assertEqual(sm["graded"], 2)
        self.assertEqual(sm["correct"], 2)
        self.assertEqual(sm["incorrect"], 0)
        self.assertEqual(sm["scorePercent"], 100)
        self.assertEqual(sm["totalInModule"], 2)
        self.assertEqual(sm["answerCount"], 2)

    def test_perfect_section_quiz_marks_section_completed_in_progress(self):
        modules = FakeLearningModulesCollection()
        _seed_score_qa_module(modules)
        progress = FakeLearningProgressCollection()
        uid = ObjectId()
        q1, q2 = _seed_two_questions(
            self.questions,
            section_id="score-section",
        )
        out = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="u@example.com",
            module_id=SCORE_QA_MODULE,
            payload={
                "sectionId": "score-section",
                "answers": [
                    {"questionId": q1, "selectedOptionId": "a"},
                    {"questionId": q2, "selectedOptionId": "b"},
                ],
            },
            progress_collection=progress,
            user_id=uid,
            modules_collection=modules,
        )
        self.assertTrue(out["ok"])
        row = progress.docs[0]
        self.assertEqual(row.get("moduleId"), SCORE_QA_MODULE)
        self.assertIn("score-section", row.get("sectionIdsCompleted") or [])

    def test_half_correct_is_50_percent(self):
        q1, q2 = _seed_two_questions(self.questions)
        out = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="u@example.com",
            module_id=SCORE_QA_MODULE,
            payload={
                "answers": [
                    {"questionId": q1, "selectedOptionId": "a"},
                    {"questionId": q2, "selectedOptionId": "y"},
                ]
            },
        )
        self.assertTrue(out["ok"])
        sm = out["data"]["summary"]
        self.assertEqual(sm["graded"], 2)
        self.assertEqual(sm["correct"], 1)
        self.assertEqual(sm["incorrect"], 1)
        self.assertEqual(sm["scorePercent"], 50)

    def test_one_of_three_correct_rounds_score_percent(self):
        """100 * 1 / 3 rounds to 33 (Python round half-to-even not applied for this fraction)."""
        ids = []
        for i, correct in enumerate(["c1", "c2", "c3"]):
            oid = ObjectId()
            ids.append(str(oid))
            self.questions._docs.append(
                {
                    "_id": oid,
                    "moduleId": SCORE_QA_MODULE,
                    "order": i,
                    "prompt": "P" + str(i),
                    "type": "single_choice",
                    "questionRole": "quiz",
                    "options": [{"id": correct, "label": correct}],
                    "correctOptionId": correct,
                    "feedbackCorrect": "y",
                    "feedbackIncorrect": "n",
                }
            )
        out = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="u@example.com",
            module_id=SCORE_QA_MODULE,
            payload={
                "answers": [
                    {"questionId": ids[0], "selectedOptionId": "c1"},
                    {"questionId": ids[1], "selectedOptionId": "wrong"},
                    {"questionId": ids[2], "selectedOptionId": "wrong"},
                ]
            },
        )
        self.assertTrue(out["ok"])
        sm = out["data"]["summary"]
        self.assertEqual(sm["graded"], 3)
        self.assertEqual(sm["correct"], 1)
        self.assertEqual(sm["scorePercent"], 33)

    def test_answer_count_includes_ungraded_placeholder_rows(self):
        """Invalid / missing questions produce feedback rows but do not increase `graded`."""
        q1, _ = _seed_two_questions(self.questions)
        phantom = str(ObjectId())
        out = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="u@example.com",
            module_id=SCORE_QA_MODULE,
            payload={
                "answers": [
                    {"questionId": q1, "selectedOptionId": "a"},
                    {"questionId": phantom, "selectedOptionId": "r"},
                ]
            },
        )
        self.assertTrue(out["ok"])
        sm = out["data"]["summary"]
        self.assertEqual(sm["graded"], 1)
        self.assertEqual(sm["correct"], 1)
        self.assertEqual(sm["scorePercent"], 100)
        self.assertEqual(sm["answerCount"], 2)
        self.assertEqual(len(out["data"]["results"]), 2)

    def test_persisted_quiz_result_matches_response_summary(self):
        q1, q2 = _seed_two_questions(self.questions)
        out = evaluate_submission(
            self.questions,
            self.attempts,
            self.quiz_results,
            user_email="u@example.com",
            module_id=SCORE_QA_MODULE,
            payload={
                "answers": [
                    {"questionId": q1, "selectedOptionId": "x"},
                    {"questionId": q2, "selectedOptionId": "b"},
                ]
            },
        )
        self.assertTrue(out["ok"])
        sm = out["data"]["summary"]
        row = self.quiz_results._docs[0]
        self.assertEqual(row["scorePercent"], sm["scorePercent"])
        self.assertEqual(row["graded"], sm["graded"])
        self.assertEqual(row["correct"], sm["correct"])
        self.assertEqual(row["incorrect"], sm["incorrect"])
        self.assertEqual(row["answerCount"], sm["answerCount"])


class QuizScoreDisplayQaTests(unittest.TestCase):
    """HTTP: JSON APIs match computed scores; HTML shells wire the same detail/list endpoints (scores render via JS)."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        _seed_score_qa_module(self.modules)
        self.questions = FakeLearningQuestionsCollection()
        self.attempts = FakeLearningQuestionAttemptsCollection()
        self.quiz_results = FakeLearningQuizResultsCollection()
        self.progress = FakeLearningProgressCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_questions_collection=self.questions,
            learning_question_attempts_collection=self.attempts,
            learning_quiz_results_collection=self.quiz_results,
            learning_progress_collection=self.progress,
        )
        self.client = self.app.test_client()

    def test_api_list_detail_and_html_pages_reflect_half_score(self):
        _login_student(self.client, self.users)
        q1, q2 = _seed_two_questions(self.questions)
        user = self.users.find_one({"email": "scoreqa@example.com"}) or {}
        unlock_module_quiz_phases(
            progress_collection=self.progress,
            modules_collection=self.modules,
            questions_collection=self.questions,
            user_id=user.get("_id"),
            module_id=SCORE_QA_MODULE,
        )
        sub = self.client.post(
            f"/api/student/modules/{SCORE_QA_MODULE}/answers",
            json={
                "answers": [
                    {"questionId": q1, "selectedOptionId": "a"},
                    {"questionId": q2, "selectedOptionId": "y"},
                ]
            },
        )
        self.assertEqual(sub.status_code, 200)
        body = sub.get_json() or {}
        self.assertEqual((body.get("summary") or {}).get("scorePercent"), 50)
        sid = body.get("submissionId")
        self.assertTrue(sid)

        listed = self.client.get("/api/student/quiz-results")
        self.assertEqual(listed.status_code, 200)
        rows = (listed.get_json() or {}).get("results") or []
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].get("scorePercent"), 50)

        detail = self.client.get(f"/api/student/quiz-results/{sid}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual((detail.get_json() or {}).get("summary", {}).get("scorePercent"), 50)

        page = self.client.get(f"/quiz-results/{sid}")
        self.assertEqual(page.status_code, 200)
        raw = page.data
        self.assertIn(b"Your score", raw)
        self.assertIn(b'id="qr-pct"', raw)
        self.assertIn(f"/api/student/quiz-results/{sid}".encode(), raw)

        list_page = self.client.get("/quiz-results")
        self.assertEqual(list_page.status_code, 200)
        list_raw = list_page.data
        self.assertIn(b"Quiz results", list_raw)
        self.assertIn(b"/api/student/quiz-results", list_raw)


if __name__ == "__main__":
    unittest.main()
