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

    def test_update_and_delete_user_endpoints(self):
        create_response = self.client.post(
            "/api/users",
            json={
                "fullName": "Roni Tal",
                "email": "roni@example.com",
                "password": "StrongPass123",
            },
        )
        created_user = create_response.get_json()

        update_response = self.client.put(
            f"/api/users/{created_user['id']}",
            json={"role": "admin"},
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.get_json()["role"], "admin")

        delete_response = self.client.delete(f"/api/users/{created_user['id']}")
        self.assertEqual(delete_response.status_code, 200)

        get_response = self.client.get("/api/users?email=roni@example.com")
        self.assertEqual(get_response.status_code, 404)


class FakeDbManager:
    def get_users_collection(self):
        raise ConnectionError("db unavailable")

    def check_connection(self):
        return False

    def close(self):
        return None


class ApiErrorHandlingTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(db_manager=FakeDbManager())
        self.client = self.app.test_client()

    def test_returns_503_when_db_unavailable(self):
        response = self.client.get("/api/users?email=missing@example.com")
        self.assertEqual(response.status_code, 503)

    def test_health_endpoint_reports_error(self):
        response = self.client.get("/api/health/db")
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
