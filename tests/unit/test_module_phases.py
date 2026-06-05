"""Unit tests for lessons → practice → quiz phase gating."""

from __future__ import annotations

import unittest

from bson import ObjectId

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.progress_service import (
    build_module_phase_progress,
    mark_student_lesson_completed,
    mark_student_practice_completed,
)
from app_core.user_service import hash_password

from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeUsersCollection,
)


class ModulePhaseProgressTests(unittest.TestCase):
    def setUp(self):
        self.progress = FakeLearningProgressCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.user_id = ObjectId()

    def test_lessons_must_complete_before_practice_phase(self):
        mod = self.modules.find_one({"moduleId": "devops-intro"})
        phases = build_module_phase_progress(
            mod,
            None,
            practice_section_ids=["devops-overview", "devops-pipeline"],
        )
        self.assertFalse(phases["lessonsComplete"])
        self.assertFalse(phases["practiceComplete"])

        mark_student_lesson_completed(
            self.progress,
            self.modules,
            user_id=self.user_id,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        row = self.progress.find_one({"userId": self.user_id, "moduleId": "devops-intro"})
        phases = build_module_phase_progress(
            mod,
            row,
            practice_section_ids=["devops-overview", "devops-pipeline"],
        )
        self.assertFalse(phases["lessonsComplete"])

        mark_student_lesson_completed(
            self.progress,
            self.modules,
            user_id=self.user_id,
            module_id="devops-intro",
            section_id="devops-pipeline",
        )
        mark_student_lesson_completed(
            self.progress,
            self.modules,
            user_id=self.user_id,
            module_id="devops-intro",
            section_id="devops-release",
        )
        row = self.progress.find_one({"userId": self.user_id, "moduleId": "devops-intro"})
        phases = build_module_phase_progress(
            mod,
            row,
            practice_section_ids=["devops-overview", "devops-pipeline"],
        )
        self.assertTrue(phases["lessonsComplete"])
        self.assertFalse(phases["practiceComplete"])

    def test_practice_complete_unlocks_quiz_phase(self):
        for sid in ("devops-overview", "devops-pipeline", "devops-release"):
            mark_student_lesson_completed(
                self.progress,
                self.modules,
                user_id=self.user_id,
                module_id="devops-intro",
                section_id=sid,
            )
        for sid in ("devops-overview", "devops-pipeline"):
            mark_student_practice_completed(
                self.progress,
                self.modules,
                user_id=self.user_id,
                module_id="devops-intro",
                section_id=sid,
            )
        mod = self.modules.find_one({"moduleId": "devops-intro"})
        row = self.progress.find_one({"userId": self.user_id, "moduleId": "devops-intro"})
        phases = build_module_phase_progress(
            mod,
            row,
            practice_section_ids=["devops-overview", "devops-pipeline"],
        )
        self.assertTrue(phases["practiceComplete"])


class ModulePhaseRouteTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.progress = FakeLearningProgressCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_progress_collection=self.progress,
        )
        self.client = self.app.test_client()
        self.users.insert_one(
            {
                "userName": "phase",
                "email": "phase@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
                "enrolledModules": ["devops-intro"],
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "phase@example.com", "password": "StrongPass123"},
        )

    def test_practice_page_redirects_without_lessons(self):
        r = self.client.get("/learn/devops-intro/practice", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/learn/devops-intro", r.headers.get("Location", ""))

    def test_lessons_complete_redirects_to_practice_page(self):
        for sid in ("devops-overview", "devops-pipeline", "devops-release"):
            self.client.post(
                "/api/student/learning-progress",
                json={
                    "moduleId": "devops-intro",
                    "sectionId": sid,
                    "lessonCompleted": True,
                },
            )
        r = self.client.get("/learn/devops-intro", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/practice", r.headers.get("Location", ""))
        review = self.client.get(
            "/learn/devops-intro/lesson/devops-overview?review=1"
        )
        self.assertEqual(review.status_code, 200)
        self.assertIn(b"syncit-lesson-page-card", review.get_data())

    def test_lessons_tab_loads_after_all_lessons_complete(self):
        for sid in ("devops-overview", "devops-pipeline", "devops-release"):
            self.client.post(
                "/api/student/learning-progress",
                json={
                    "moduleId": "devops-intro",
                    "sectionId": sid,
                    "lessonCompleted": True,
                },
            )
        page = self.client.get("/learn/devops-intro/practice", follow_redirects=True)
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("/lesson/", html)
        self.assertIn("review=1", html)
        lessons_tab = self.client.get("/learn/devops-intro", follow_redirects=False)
        self.assertEqual(lessons_tab.status_code, 302)
        self.assertIn("/practice", lessons_tab.headers.get("Location", ""))
        # Phase bar Lessons link must open lesson pages, not bounce to practice.
        import re

        m = re.search(r'href="([^"]+/lesson/[^"]+)"', html)
        self.assertIsNotNone(m, html[:500])
        lesson_page = self.client.get(m.group(1))
        self.assertEqual(lesson_page.status_code, 200)
        self.assertIn("syncit-lesson-page-card", lesson_page.get_data(as_text=True))

    def test_single_lesson_page_loads(self):
        r = self.client.get("/learn/devops-intro/lesson/devops-overview")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("Finish lesson", html)
        self.assertIn("syncit-lesson-page-card", html)
        self.assertIn("Why DevOps matters", html)
        self.assertNotIn("syncit-module-sidebar", html)

    def test_finish_lesson_advances_to_next_page(self):
        self.client.post(
            "/api/student/learning-progress",
            json={
                "moduleId": "devops-intro",
                "sectionId": "devops-overview",
                "lessonCompleted": True,
            },
        )
        r = self.client.post(
            "/learn/devops-intro/lesson/devops-overview/complete",
            follow_redirects=False,
        )
        self.assertEqual(r.status_code, 302)
        loc = r.headers.get("Location", "")
        self.assertIn("devops-pipeline", loc)
        self.assertIn("/lesson/", loc)


if __name__ == "__main__":
    unittest.main()
