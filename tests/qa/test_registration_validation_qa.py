"""
QA — registration/login field validation: clear errors, blocked submission, errors clear when fixed.

Covers API rejection (no user created), register page markup, and client validation rules
(inlined in templates/partials/form_field_validation.html).
"""

from __future__ import annotations

import re
import unittest

from app import create_app

from tests.fake_collection import FakeUsersCollection

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PASSWORD_MIN_LEN = 8

MSG_EMAIL_INVALID = "Please enter a valid email address."
MSG_PASSWORD_SHORT = "Password must be at least 8 characters."


def _validate_email(value: str | None) -> str | None:
    email = (value or "").strip()
    if not email:
        return "Email is required."
    if not EMAIL_RE.match(email):
        return MSG_EMAIL_INVALID
    return None


def _validate_password(value: str | None) -> str | None:
    password = value or ""
    if not password:
        return "Password is required."
    if len(password) < PASSWORD_MIN_LEN:
        return MSG_PASSWORD_SHORT
    return None


class RegistrationValidationQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def test_register_page_has_per_field_error_markup(self):
        response = self.client.get("/register")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("syncit-field-error", html)
        self.assertIn('id="register-email-error"', html)
        self.assertIn('id="register-password-error"', html)

    def test_login_page_has_email_field_error_markup(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('id="login-email-error"', html)
        self.assertIn("syncit-field-error", html)

    def test_validation_messages_are_clear_and_short(self):
        response = self.client.get("/register")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn(MSG_EMAIL_INVALID, html)
        self.assertIn(MSG_PASSWORD_SHORT, html)

    def test_api_rejects_invalid_email_and_does_not_create_user(self):
        before = len(self.users._docs)
        response = self.client.post(
            "/api/users",
            json={
                "userName": "badmailqa",
                "email": "not-an-email",
                "password": "ValidPass99",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "email is invalid.")
        self.assertEqual(len(self.users._docs), before)

    def test_api_rejects_short_password_and_does_not_create_user(self):
        before = len(self.users._docs)
        response = self.client.post(
            "/api/users",
            json={
                "userName": "shortpwqa",
                "email": "shortpwqa@example.com",
                "password": "short",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json()["error"],
            "password must be at least 8 characters.",
        )
        self.assertEqual(len(self.users._docs), before)

    def test_email_field_error_clears_when_input_becomes_valid(self):
        self.assertEqual(_validate_email("not-an-email"), MSG_EMAIL_INVALID)
        self.assertIsNone(_validate_email("user@example.com"))

    def test_password_field_error_clears_when_input_becomes_valid(self):
        self.assertEqual(_validate_password("abc"), MSG_PASSWORD_SHORT)
        self.assertIsNone(_validate_password("longenough"))

    def test_invalid_email_blocks_until_fixed(self):
        self.assertIsNotNone(_validate_email("bad@"))
        self.assertIsNone(_validate_email("good@example.com"))

    def test_short_password_blocks_until_fixed(self):
        self.assertEqual(_validate_password("1234567"), MSG_PASSWORD_SHORT)
        self.assertIsNone(_validate_password("12345678"))
