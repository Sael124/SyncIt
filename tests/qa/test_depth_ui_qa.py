"""
QA — BSPMT3-320 layered background and depth tokens on key pages.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from app import create_app
from app_core.user_service import hash_password

from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES

from tests.fake_collection import FakeLearningModulesCollection, FakeUsersCollection

REPO_ROOT = Path(__file__).resolve().parents[2]


class DepthUiQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
        )
        self.client = self.app.test_client()

    def _seed_student(self):
        self.users.insert_one(
            {
                "userName": "depthstu",
                "email": "depthstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
                "enrolledModules": ["devops-intro"],
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "depthstu@example.com", "password": "StrongPass123"},
        )

    def _seed_admin(self):
        self.users.insert_one(
            {
                "userName": "depthadm",
                "email": "depthadm@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "depthadm@example.com", "password": "AdminPass999!"},
        )

    def test_syncit_css_documents_depth_tokens(self):
        css = (REPO_ROOT / "static" / "syncit.css").read_text(encoding="utf-8")
        for token in (
            "--syncit-bg:",
            "--syncit-surface:",
            "--syncit-surface-elevated:",
            "--syncit-border:",
            "--syncit-shadow-elevated:",
            "syncit-depth-ui",
        ):
            self.assertIn(token, css)

    def test_login_page_uses_depth_shell(self):
        page = self.client.get("/login")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"syncit-auth-animated-bg", page.data)
        self.assertIn(b"syncit-auth-brand", page.data)
        self.assertIn(b"syncit-card", page.data)

    def test_student_dashboard_uses_depth_shell(self):
        self._seed_student()
        page = self.client.get("/dashboard/student")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"syncit-depth-ui", page.data)
        self.assertIn(b"syncit-student-hub-card", page.data)

    def test_admin_dashboard_uses_depth_shell(self):
        self._seed_admin()
        page = self.client.get("/dashboard/admin")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"syncit-depth-ui", page.data)

    def test_module_learning_page_uses_depth_shell(self):
        self._seed_student()
        page = self.client.get("/learn/devops-intro/lesson/devops-overview")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"syncit-depth-ui", page.data)
        self.assertIn(b"syncit-lesson-page-card", page.data)
