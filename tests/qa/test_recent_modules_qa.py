import unittest

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from tests.fake_collection import FakeLearningModulesCollection, FakeUsersCollection
from tests.learning_test_helpers import open_module
from tests.qa.enrollment_helpers import enroll_modules


class RecentModulesQaTests(unittest.TestCase):
    """QA-focused coverage for recent module tracking and ordering."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
        )
        self.client = self.app.test_client()

    def _login_student(self, email: str = "recentqa@example.com", user_name: str = "recentqa") -> None:
        self.client.post(
            "/api/users",
            json={
                "userName": user_name,
                "email": email,
                "password": "StrongPass123",
            },
        )
        self.client.post("/api/session/login", json={"email": email, "password": "StrongPass123"})

    def test_recent_modules_tracks_when_student_opens_module(self):
        self._login_student()
        enroll_modules(self.users, "recentqa@example.com", "devops-intro")
        open_res = open_module(self.client, "devops-intro")
        self.assertEqual(open_res.status_code, 200)

        recent_res = self.client.get("/api/student/recent-modules")
        self.assertEqual(recent_res.status_code, 200)
        rows = (recent_res.get_json() or {}).get("recentModules") or []
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].get("moduleId"), "devops-intro")
        self.assertTrue(rows[0].get("accessedAt"))

    def test_recent_modules_are_newest_first_and_deduped(self):
        self._login_student(email="recentqa2@example.com", user_name="recentqa2")
        enroll_modules(self.users, "recentqa2@example.com", "devops-intro", "git-collab")
        open_module(self.client, "devops-intro")
        open_module(self.client, "git-collab")
        open_module(self.client, "devops-intro")

        recent_res = self.client.get("/api/student/recent-modules")
        self.assertEqual(recent_res.status_code, 200)
        rows = (recent_res.get_json() or {}).get("recentModules") or []
        self.assertEqual([row.get("moduleId") for row in rows], ["devops-intro", "git-collab"])
        self.assertEqual(sum(1 for row in rows if row.get("moduleId") == "devops-intro"), 1)

    def test_recent_modules_endpoint_limit_is_enforced(self):
        self._login_student(email="recentqa3@example.com", user_name="recentqa3")
        enroll_modules(
            self.users,
            "recentqa3@example.com",
            "devops-intro",
            "git-collab",
            "cicd-lab",
        )
        open_module(self.client, "devops-intro")
        open_module(self.client, "git-collab")
        open_module(self.client, "cicd-lab")
        user = self.users.find_one({"email": "recentqa3@example.com"}) or {}
        seed = [
            {
                "moduleId": f"m-{i}",
                "title": f"Module {i}",
                "href": f"/learn/m-{i}",
                "accessedAt": user["recentModules"][0]["accessedAt"],
            }
            for i in range(10)
        ]
        self.users.update_one({"_id": user["_id"]}, {"$set": {"recentModules": seed}})
        recent_res = self.client.get("/api/student/recent-modules")
        rows = (recent_res.get_json() or {}).get("recentModules") or []
        self.assertEqual(len(rows), 5)


if __name__ == "__main__":
    unittest.main()
