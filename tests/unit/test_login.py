import unittest

from app import create_app
from tests.fake_collection import FakeUsersCollection


class LoginApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def test_login_succeeds_with_valid_credentials(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "logme",
                "email": "logme@example.com",
                "password": "StrongPass123",
            },
        )
        response = self.client.post(
            "/api/session/login",
            json={"email": "logme@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        self.assertEqual(body.get("email"), "logme@example.com")
        self.assertEqual(body.get("userName"), "logme")

    def test_login_fails_with_wrong_password(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "logbad",
                "email": "logbad@example.com",
                "password": "StrongPass123",
            },
        )
        response = self.client.post(
            "/api/session/login",
            json={"email": "logbad@example.com", "password": "WrongPass123"},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
