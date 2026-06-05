"""
Mirrors CI smoke: learner progress + phased module pages (in-memory).
"""

from __future__ import annotations

import unittest

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.questions_defaults import BUILTIN_QUESTIONS_BY_MODULE
from bson import ObjectId
from app_core.user_service import hash_password
from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeLearningQuestionAttemptsCollection,
    FakeLearningQuestionsCollection,
    FakeLearningQuizResultsCollection,
    FakeUsersCollection,
)


class SmokeProgressFlowTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.questions = FakeLearningQuestionsCollection()
        for i, row in enumerate(BUILTIN_QUESTIONS_BY_MODULE.get("devops-intro", [])):
            doc = dict(row)
            doc["_id"] = ObjectId()
            doc.setdefault("order", i)
            self.questions._docs.append(doc)
        self.progress = FakeLearningProgressCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_questions_collection=self.questions,
            learning_question_attempts_collection=FakeLearningQuestionAttemptsCollection(),
            learning_quiz_results_collection=FakeLearningQuizResultsCollection(),
            learning_progress_collection=self.progress,
        )
        self.client = self.app.test_client()
        self.email = "smoke-progress@example.com"
        self.password = "StrongPass123"

    def _enroll_and_login(self, email: str | None = None, *, user_name: str = "smokeprog"):
        email = email or self.email
        if not self.users.find_one({"email": email.strip().lower()}):
            self.client.post(
                "/api/users",
                json={"userName": user_name, "email": email, "password": self.password},
            )
        self.client.post("/api/session/logout")
        login = self.client.post(
            "/api/session/login", json={"email": email, "password": self.password}
        )
        self.assertEqual(login.status_code, 200, login.get_data(as_text=True))
        user = self.users.find_one({"email": email.strip().lower()}) or {}
        self.assertIn("_id", user)
        enrolled = sorted(
            set(user.get("enrolledModules") or [])
            | {"devops-intro", "git-collab", "cicd-lab", "jira-fundamentals"}
        )
        self.users.update_one({"_id": user["_id"]}, {"$set": {"enrolledModules": enrolled}})

    def test_ci_smoke_learner_progress_and_phased_pages(self):
        self._enroll_and_login()

        r = self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        self.assertEqual(r.status_code, 200)
        prog = self.client.get("/api/student/learning-progress").get_json() or {}
        self.assertEqual(prog.get("lessonsCompleted"), 0)

        r = self.client.post(
            "/api/student/learning-progress",
            json={
                "moduleId": "devops-intro",
                "sectionId": "devops-overview",
                "lessonCompleted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        prog = self.client.get("/api/student/learning-progress").get_json() or {}
        self.assertEqual(prog.get("modulesStarted"), 1)
        self.assertEqual(prog.get("lessonsCompleted"), 1)
        dev = next((x for x in prog.get("byModule") or [] if x.get("moduleId") == "devops-intro"), None)
        self.assertIsNotNone(dev)
        self.assertEqual(dev.get("completionPercent"), 0)
        self.assertEqual(dev.get("sectionsCompletedCount"), 0)

        home = self.client.get("/api/student/home").get_json() or {}
        self.assertIn("progress", home)
        self.assertEqual(home.get("progressPercent"), 0)
        mod = next((x for x in home.get("learningModules") or [] if x.get("id") == "devops-intro"), None)
        self.assertIsNotNone(mod)
        self.assertEqual(mod.get("completionPercent"), 0)
        self.assertEqual((home.get("stats") or {}).get("lessonsCompleted"), 1)

        qs = self.client.get(
            "/api/student/modules/devops-intro/questions"
            "?sectionId=devops-overview&questionRole=practice"
        ).get_json() or {}
        practice_qs = qs.get("questions") or []
        self.assertGreaterEqual(len(practice_qs), 1)
        qid = practice_qs[0]["id"]
        self.assertEqual(practice_qs[0].get("sectionId"), "devops-overview")
        self.assertEqual(practice_qs[0].get("questionRole"), "practice")

        check = self.client.post(
            "/api/student/modules/devops-intro/sections/devops-overview/practice-check",
            json={"answers": [{"questionId": qid, "selectedOptionId": "a"}]},
        )
        self.assertEqual(check.status_code, 200)
        self.assertTrue((check.get_json() or {}).get("summary", {}).get("allCorrect"))

        quiz_qs = (
            self.client.get(
                "/api/student/modules/devops-intro/questions"
                "?sectionId=devops-overview&questionRole=quiz"
            ).get_json()
            or {}
        ).get("questions") or []
        self.assertGreaterEqual(len(quiz_qs), 1)
        self.assertEqual(quiz_qs[0].get("questionRole"), "quiz")

        learn = self.client.get("/learn/devops-intro", follow_redirects=True)
        self.assertEqual(learn.status_code, 200)
        html = learn.get_data()
        self.assertIn(b"syncit-lesson-page-card", html)
        self.assertIn(b"Finish lesson", html)
        self.assertNotIn(b"syncit-module-sidebar", html)
        self.assertNotIn(b"lesson-quiz-block", html)

        practice_page = self.client.get("/learn/devops-intro/practice", follow_redirects=False)
        self.assertEqual(practice_page.status_code, 302)

        email2 = "smoke-resume-quiz@example.com"
        self._enroll_and_login(email2, user_name="smokeres")
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-pipeline"},
        )
        home2 = self.client.get("/api/student/home").get_json() or {}
        resume = home2.get("resume") or {}
        self.assertTrue(resume.get("available"))
        href = resume.get("resumeHref") or ""
        self.assertIn("devops-pipeline", href)
        self.assertIn("/learn/devops-intro", href)
        self.assertNotIn("step=quiz", href)

        resume_page = self.client.get(href, follow_redirects=True)
        self.assertEqual(resume_page.status_code, 200)
        body = resume_page.get_data()
        self.assertIn(b"syncit-lesson-page-card", body)
        self.assertIn(b"Finish lesson", body)


if __name__ == "__main__":
    unittest.main()
