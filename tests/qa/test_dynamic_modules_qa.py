import unittest

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from tests.fake_collection import FakeLearningModulesCollection, FakeUsersCollection
from tests.qa.enrollment_helpers import enroll_modules


class DynamicModulesQaTests(unittest.TestCase):
    """QA-focused coverage for dynamic module loading and editing behavior."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
        )
        self.client = self.app.test_client()

    def _login_student(self, email: str = "qastudent@example.com") -> None:
        self.client.post(
            "/api/users",
            json={
                "userName": "qastudent",
                "email": email,
                "password": "StrongPass123",
            },
        )
        self.client.post("/api/session/login", json={"email": email, "password": "StrongPass123"})

    def _login_admin(self, email: str = "qaadmin@example.com", password: str = "QaAdmin999!") -> None:
        from app_core.user_service import hash_password

        self.users.insert_one(
            {
                "userName": "qaadmin",
                "email": email,
                "passwordHash": hash_password(password),
                "role": "admin",
            }
        )
        self.client.post("/api/session/login", json={"email": email, "password": password})

    def test_student_loads_dynamic_modules_from_api(self):
        self._login_student()
        enroll_modules(self.users, "qastudent@example.com", "devops-intro")
        list_res = self.client.get("/api/student/modules")
        self.assertEqual(list_res.status_code, 200)
        modules = (list_res.get_json() or {}).get("learningModules") or []
        self.assertGreaterEqual(len(modules), 1)
        self.assertTrue(any(m.get("id") == "devops-intro" for m in modules))

        details_res = self.client.get("/api/student/modules/devops-intro")
        self.assertEqual(details_res.status_code, 200)
        details = details_res.get_json() or {}
        self.assertEqual(details.get("id"), "devops-intro")
        self.assertGreaterEqual(len(details.get("sections") or []), 1)

    def test_admin_edit_is_visible_to_student_immediately(self):
        self._login_admin()
        update_res = self.client.put(
            "/api/admin/modules/devops-intro",
            json={
                "title": "DevOps fundamentals QA",
                "description": "Edited by QA test",
                "status": "active",
                "isPublished": True,
                "order": 0,
                "sections": [
                    {
                        "sectionId": "devops-overview",
                        "title": "Overview QA",
                        "content": "Updated by QA flow",
                        "order": 0,
                    }
                ],
            },
        )
        self.assertEqual(update_res.status_code, 200)
        self.client.post("/api/session/logout")

        self._login_student(email="qastudent2@example.com")
        details_res = self.client.get("/api/student/modules/devops-intro")
        self.assertEqual(details_res.status_code, 200)
        body = details_res.get_json() or {}
        self.assertEqual(body.get("title"), "DevOps fundamentals QA")
        self.assertEqual((body.get("sections") or [])[0].get("content"), "Updated by QA flow")

    def test_admin_update_rejects_invalid_payload(self):
        self._login_admin(email="qaadmin2@example.com", password="QaAdmin222!")
        res = self.client.put(
            "/api/admin/modules/devops-intro",
            json={
                "sections": [{"sectionId": "s1", "title": "Bad", "content": "", "order": 0}],
            },
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("sections", (res.get_json() or {}).get("error", "").lower())


if __name__ == "__main__":
    unittest.main()
