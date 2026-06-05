"""Unit tests for signed-in password changes."""

from __future__ import annotations

import unittest

from app import create_app
from app_core.user_service import change_own_password, hash_password

from tests.fake_collection import FakeUsersCollection


class ChangeOwnPasswordServiceTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.users.insert_one(
            {
                "userName": "stu",
                "email": "stu@example.com",
                "passwordHash": hash_password("OldPass123"),
                "role": "student",
            }
        )
        self.user_id = self.users.find_one({"email": "stu@example.com"})["_id"]

    def test_changes_password_when_current_is_correct(self):
        result = change_own_password(
            self.users,
            user_id=self.user_id,
            current_password="OldPass123",
            new_password="NewPass456",
        )
        self.assertTrue(result.get("ok"))
        from app_core.user_service import verify_password

        updated = self.users.find_one({"_id": self.user_id})
        self.assertTrue(verify_password(updated["passwordHash"], "NewPass456"))
        self.assertFalse(verify_password(updated["passwordHash"], "OldPass123"))

    def test_rejects_wrong_current_password(self):
        result = change_own_password(
            self.users,
            user_id=self.user_id,
            current_password="WrongPass",
            new_password="NewPass456",
        )
        self.assertFalse(result.get("ok"))
        self.assertEqual(result.get("status"), 401)

    def test_rejects_short_new_password(self):
        result = change_own_password(
            self.users,
            user_id=self.user_id,
            current_password="OldPass123",
            new_password="short",
        )
        self.assertFalse(result.get("ok"))
        self.assertEqual(result.get("status"), 400)


class ChangeOwnPasswordApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()
        self.users.insert_one(
            {
                "userName": "stuapi",
                "email": "stuapi@example.com",
                "passwordHash": hash_password("OldPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "stuapi@example.com", "password": "OldPass123"},
        )

    def test_api_updates_password(self):
        resp = self.client.post(
            "/api/profile/password",
            json={"currentPassword": "OldPass123", "newPassword": "FreshPass99"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue((resp.get_json() or {}).get("ok"))

        old_login = self.client.post(
            "/api/session/login",
            json={"email": "stuapi@example.com", "password": "OldPass123"},
        )
        self.assertEqual(old_login.status_code, 401)

        self.client.post("/api/session/logout")
        new_login = self.client.post(
            "/api/session/login",
            json={"email": "stuapi@example.com", "password": "FreshPass99"},
        )
        self.assertEqual(new_login.status_code, 200)

    def test_api_requires_auth(self):
        self.client.post("/api/session/logout")
        resp = self.client.post(
            "/api/profile/password",
            json={"currentPassword": "OldPass123", "newPassword": "FreshPass99"},
        )
        self.assertEqual(resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
