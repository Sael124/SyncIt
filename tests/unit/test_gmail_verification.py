import os
import unittest
from unittest.mock import patch

from app import create_app
from app_core.gmail_verification import (
    generate_verification_code,
    gmail_validation_error,
    normalize_gmail,
    store_login_verification,
    verify_login_code,
)
from app_core.user_service import authenticate_user, create_user, hash_password
from tests.fake_collection import FakeUsersCollection


class GmailVerificationTests(unittest.TestCase):
    def test_normalize_gmail_maps_googlemail(self):
        self.assertEqual(normalize_gmail("User.Name@GoogleMail.com"), "user.name@gmail.com")

    def test_gmail_validation_rejects_non_gmail(self):
        self.assertEqual(
            gmail_validation_error("student@example.com"),
            "Only Gmail addresses are allowed. Use your @gmail.com address.",
        )

    def test_gmail_validation_accepts_gmail(self):
        self.assertIsNone(gmail_validation_error("student.name@gmail.com"))

    def test_generate_verification_code_is_four_digits(self):
        code = generate_verification_code()
        self.assertRegex(code, r"^\d{4}$")

    def test_login_verification_round_trip(self):
        users = FakeUsersCollection()
        users.insert_one(
            {
                "userName": "gmailstu",
                "email": "gmailstu@gmail.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        user = users.find_one({"email": "gmailstu@gmail.com"})
        code = "1234"
        store_login_verification(users, user_id=user["_id"], code=code, expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc) + __import__("datetime").timedelta(minutes=5))
        refreshed = users.find_one({"email": "gmailstu@gmail.com"})
        self.assertIsNone(verify_login_code(refreshed, "1234"))
        self.assertEqual(verify_login_code(refreshed, "9999"), "Invalid verification code.")


class GmailAuthPolicyTests(unittest.TestCase):
    def test_relaxed_auth_allows_example_login_without_code(self):
        users = FakeUsersCollection()
        app = create_app(users_collection=users)
        client = app.test_client()
        users.insert_one(
            {
                "userName": "logme",
                "email": "logme@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        response = client.post(
            "/api/session/login",
            json={"email": "logme@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        self.assertEqual(body.get("email"), "logme@example.com")
        self.assertIn("redirect", body)

    def test_strict_gmail_rejects_example_registration(self):
        users = FakeUsersCollection()
        app = create_app(users_collection=users)
        app.config["SYNCIT_RELAX_AUTH"] = False
        app.config["TESTING"] = True
        client = app.test_client()
        with patch.dict(os.environ, {"CI": "", "GMAIL_AUTH_RELAX": ""}, clear=False):
            response = client.post(
                "/api/users",
                json={
                    "userName": "badmail",
                    "email": "badmail@example.com",
                    "password": "StrongPass123",
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Gmail", response.get_json().get("error", ""))


    def test_strict_gmail_login_succeeds_without_code(self):
        users = FakeUsersCollection()
        app = create_app(users_collection=users)
        app.config["SYNCIT_RELAX_AUTH"] = False
        client = app.test_client()
        users.insert_one(
            {
                "userName": "gmailuser",
                "email": "gmailuser@gmail.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        response = client.post(
            "/api/session/login",
            json={"email": "gmailuser@gmail.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        self.assertNotIn("requiresVerification", body)
        self.assertIn("redirect", body)


if __name__ == "__main__":
    unittest.main()
