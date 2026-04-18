import unittest
from typing import Optional

from app import create_app
from tests.fake_collection import FakeUsersCollection


def _u(name: str, email: str, pwd: str = "StrongPass123", user_name: Optional[str] = None) -> dict:
    un = user_name or email.split("@")[0].replace(".", "")[:20]
    if len(un) < 2:
        un = "u" + un
    return {"name": name, "userName": un, "email": email, "password": pwd}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.collection = FakeUsersCollection()
        self.app = create_app(users_collection=self.collection)
        self.client = self.app.test_client()

    def test_create_user_endpoint(self):
        response = self.client.post(
            "/api/users",
            json={
                "userName": "maya_azulay",
                "email": "maya@example.com",
                "password": "StrongPass123",
            },
        )

        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertNotIn("id", body)
        self.assertNotIn("fullName", body)
        self.assertEqual(body["email"], "maya@example.com")
        self.assertEqual(body["userName"], "maya_azulay")
        self.assertEqual(body["role"], "user")
        self.assertIn("passwordHash", body)

    def test_create_user_accepts_name_field(self):
        response = self.client.post(
            "/api/users",
            json={
                "name": "Alex Rivers",
                "userName": "alexrivers",
                "email": "alex@example.com",
                "password": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertNotIn("id", body)
        self.assertNotIn("fullName", body)
        self.assertEqual(body["userName"], "alexrivers")

    def test_create_user_rejects_missing_username(self):
        response = self.client.post(
            "/api/users",
            json={"email": "minimal@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "username is required.")

    def test_create_user_rejects_invalid_email(self):
        response = self.client.post(
            "/api/users",
            json={
                "name": "Valid Name",
                "userName": "validuser99",
                "email": "not-an-email",
                "password": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "email is invalid.")

    def test_create_user_rejects_various_invalid_email_formats(self):
        base = {"userName": "emailqauser", "password": "StrongPass123"}
        invalid_emails = [
            "plainaddress",
            "@missinglocal.com",
            "missing-at-sign.com",
            "double@@sign.com",
            "user @spaces.com",
            "user@nodot",
            "",
        ]
        for bad in invalid_emails:
            with self.subTest(email=bad):
                response = self.client.post("/api/users", json={**base, "email": bad})
                self.assertEqual(response.status_code, 400, bad)
                err = response.get_json()["error"]
                self.assertIn(err, ("email is required.", "email is invalid."), bad)

    def test_create_user_rejects_empty_password(self):
        response = self.client.post(
            "/api/users",
            json={
                "userName": "passqauser",
                "email": "passqa@example.com",
                "password": "",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "password is required.")

    def test_create_user_rejects_null_password(self):
        response = self.client.post(
            "/api/users",
            json={
                "userName": "nullpassuser",
                "email": "nullpass@example.com",
                "password": None,
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "password is required.")

    def test_create_user_rejects_username_too_long(self):
        long_name = "a" * 51
        response = self.client.post(
            "/api/users",
            json={
                "userName": long_name,
                "email": "longuser@example.com",
                "password": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "username must be at most 50 characters.")

    def test_create_user_rejects_duplicate_email(self):
        payload = _u("First User", "dup@example.com", user_name="dupuser_one")
        first = self.client.post("/api/users", json=payload)
        self.assertEqual(first.status_code, 201)
        second = self.client.post("/api/users", json=payload)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.get_json()["error"], "This email is already registered.")

    def test_create_user_rejects_duplicate_username(self):
        self.client.post("/api/users", json=_u("User A", "a@example.com", user_name="sharedname"))
        second = self.client.post(
            "/api/users",
            json=_u("User B", "b@example.com", user_name="sharedname"),
        )
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.get_json()["error"], "This email is already registered.")

    def test_root_serves_home_page(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Home", response.data)
        self.assertIn(b"Register", response.data)

    def test_register_page_contains_expected_copy(self):
        response = self.client.get("/register")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Register", response.data)
        self.assertIn(b"Create account", response.data)
        self.assertIn(b"Email", response.data)
        self.assertIn(b"Password", response.data)
        self.assertIn(b"Username", response.data)
        self.assertNotIn(b"9-digit", response.data)
        self.assertIn(b"/api/users", response.data)
        self.assertIn(b"syncit-field-error", response.data)

    def test_join_page_serves_same_signup_form(self):
        response = self.client.get("/join")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Create account", response.data)
        self.assertIn(b"Username", response.data)
        self.assertIn(b"/api/users", response.data)

    def test_register_page_works_with_trailing_slash(self):
        response = self.client.get("/register/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Create account", response.data)

    def test_signup_serves_register_page(self):
        response = self.client.get("/signup")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Create account", response.data)

    def test_welcome_page_is_served(self):
        response = self.client.get("/welcome")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Registration completed", response.data)
        self.assertIn(b"Back to home", response.data)

    def test_welcome_page_works_with_trailing_slash(self):
        response = self.client.get("/welcome/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Registration completed", response.data)

    def test_get_user_by_email_endpoint(self):
        self.client.post("/api/users", json=_u("Lior Cohen", "lior@example.com", user_name="liorcohen"))
        response = self.client.get("/api/users?email=lior@example.com")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertNotIn("id", body)
        self.assertEqual(body["email"], "lior@example.com")
        self.assertEqual(body["userName"], "liorcohen")

    def test_update_and_delete_user_endpoints(self):
        self.client.post("/api/users", json=_u("Roni Tal", "roni@example.com", user_name="ronital"))
        uid = self.collection.id_for_email("roni@example.com")

        update_response = self.client.put(
            f"/api/users/{uid}",
            json={"role": "admin"},
        )
        self.assertEqual(update_response.status_code, 200)
        body = update_response.get_json()
        self.assertNotIn("id", body)
        self.assertEqual(body["role"], "admin")

        delete_response = self.client.delete(f"/api/users/{uid}")
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.get_json(), {"deleted": True})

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

    def test_health_short_path_alias_reports_error(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
