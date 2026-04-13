import unittest

from app import create_app
from tests.fake_collection import FakeUsersCollection


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.collection = FakeUsersCollection()
        self.app = create_app(users_collection=self.collection)
        self.client = self.app.test_client()

    def test_create_user_endpoint(self):
        response = self.client.post(
            "/api/users",
            json={
                "fullName": "Maya Azulay",
                "email": "maya@example.com",
                "password": "StrongPass123",
            },
        )

        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["email"], "maya@example.com")
        self.assertEqual(body["role"], "user")
        self.assertIn("passwordHash", body)

    def test_get_user_by_email_endpoint(self):
        self.client.post(
            "/api/users",
            json={
                "fullName": "Lior Cohen",
                "email": "lior@example.com",
                "password": "StrongPass123",
            },
        )
        response = self.client.get("/api/users?email=lior@example.com")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["email"], "lior@example.com")


if __name__ == "__main__":
    unittest.main()
