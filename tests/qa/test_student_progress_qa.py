"""
QA: progress retrieval accuracy, dashboard alignment, and persistence across reads.
"""

import unittest

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.user_service import hash_password

from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeUsersCollection,
)


class StudentProgressTrackingQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.users.insert_one(
            {
                "userName": "progqa",
                "email": "progqa@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.progress = FakeLearningProgressCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_progress_collection=self.progress,
        )
        self.client = self.app.test_client()

    def _login(self):
        self.client.post(
            "/api/session/login",
            json={"email": "progqa@example.com", "password": "StrongPass123"},
        )

    def test_get_progress_requires_session(self):
        r = self.client.get("/api/student/learning-progress")
        self.assertEqual(r.status_code, 401)

    def test_progress_persists_in_store_after_posts(self):
        self._login()
        self.assertEqual(len(self.progress.docs), 0)
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-release"},
        )
        self.assertEqual(len(self.progress.docs), 1)
        row = self.progress.docs[0]
        self.assertEqual(set(row.get("sectionIdsSeen") or []), {"devops-overview", "devops-release"})
        self.assertEqual(row.get("moduleCompletionPercent"), 0)

    def test_get_progress_reflects_persisted_doc(self):
        self._login()
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        self.client.post(
            "/api/student/learning-progress",
            json={
                "moduleId": "devops-intro",
                "sectionId": "devops-pipeline",
                "sectionCompleted": True,
            },
        )
        g = self.client.get("/api/student/learning-progress")
        self.assertEqual(g.status_code, 200)
        body = g.get_json() or {}
        row = next((x for x in body.get("byModule") or [] if x.get("moduleId") == "devops-intro"), None)
        self.assertIsNotNone(row)
        self.assertEqual(row.get("sectionsSeenCount"), 2)
        self.assertEqual(row.get("sectionsCompletedCount"), 1)
        self.assertEqual(row.get("completionPercent"), 33)
        self.assertEqual(body.get("lessonsCompleted"), 1)

    def test_home_and_progress_endpoint_agree(self):
        self._login()
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        home = self.client.get("/api/student/home")
        prog = self.client.get("/api/student/learning-progress")
        h = home.get_json() or {}
        p = prog.get_json() or {}
        self.assertEqual(h.get("progressPercent"), p.get("overallProgressPercent"))
        self.assertEqual((h.get("stats") or {}).get("lessonsCompleted"), p.get("lessonsCompleted"))
        self.assertEqual((h.get("stats") or {}).get("modulesStarted"), p.get("modulesStarted"))


if __name__ == "__main__":
    unittest.main()
