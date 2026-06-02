"""
QA — dark / light theme: switching, saving preference, and loading the correct mode.

Covers API persistence (user_profiles), session/cookie behaviour, and UI assets
(toggle markup, theme scripts) on login and dashboard pages.
"""

from __future__ import annotations

import re
import unittest

from bson import ObjectId

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.theme_preference import DEFAULT_THEME, normalize_theme, theme_from_profile
from app_core.user_service import hash_password

from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeUserProfilesCollection,
    FakeUsersCollection,
)


def _cookie_theme(set_cookie_header: str) -> str | None:
    if not set_cookie_header:
        return None
    match = re.search(r"syncit_theme=(dark|light)", set_cookie_header)
    return match.group(1) if match else None


class ThemeSwitchingQaTests(unittest.TestCase):
    """QA: user can switch between dark and light; each switch is reflected by the API."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.profiles = FakeUserProfilesCollection()
        self.app = create_app(
            users_collection=self.users,
            user_profiles_collection=self.profiles,
            learning_modules_collection=FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES),
        )
        self.client = self.app.test_client()
        self.client.post(
            "/api/users",
            json={
                "userName": "themeqa",
                "email": "themeqa@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "themeqa@example.com", "password": "StrongPass123"},
        )

    def test_switch_dark_to_light_to_dark(self):
        self.assertEqual(self._get_theme(), DEFAULT_THEME)

        for expected in ("light", "dark", "light"):
            put = self.client.put("/api/profile/theme", json={"theme": expected})
            self.assertEqual(put.status_code, 200, put.get_json())
            self.assertEqual((put.get_json() or {}).get("theme"), expected)
            self.assertEqual(_cookie_theme(put.headers.get("Set-Cookie", "")), expected)
            self.assertEqual(self._get_theme(), expected)

    def _get_theme(self) -> str:
        response = self.client.get("/api/profile/theme")
        self.assertEqual(response.status_code, 200)
        return (response.get_json() or {}).get("theme")


class ThemePreferencePersistenceQaTests(unittest.TestCase):
    """QA: saved theme survives logout/login and is stored on the profile document."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.profiles = FakeUserProfilesCollection()
        self.app = create_app(
            users_collection=self.users,
            user_profiles_collection=self.profiles,
            learning_modules_collection=FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES),
        )
        self.client = self.app.test_client()
        self.client.post(
            "/api/users",
            json={
                "userName": "persistqa",
                "email": "persistqa@example.com",
                "password": "StrongPass123",
            },
        )

    def test_preference_persists_across_logout_and_login(self):
        self.client.post(
            "/api/session/login",
            json={"email": "persistqa@example.com", "password": "StrongPass123"},
        )
        put = self.client.put("/api/profile/theme", json={"theme": "light"})
        self.assertEqual(put.status_code, 200)

        uid = ObjectId(self.users.id_for_email("persistqa@example.com"))
        prof = self.profiles.find_one({"userId": uid})
        self.assertEqual(prof.get("theme"), "light")

        self.client.post("/api/session/logout")
        login = self.client.post(
            "/api/session/login",
            json={"email": "persistqa@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual((login.get_json() or {}).get("theme"), "light")
        self.assertEqual(_cookie_theme(login.headers.get("Set-Cookie", "")), "light")

        after = self.client.get("/api/profile/theme")
        self.assertEqual((after.get_json() or {}).get("theme"), "light")

    def test_users_do_not_share_theme_preferences(self):
        self.users.insert_one(
            {
                "userName": "otherqa",
                "email": "otherqa@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )

        self.client.post(
            "/api/session/login",
            json={"email": "persistqa@example.com", "password": "StrongPass123"},
        )
        self.client.put("/api/profile/theme", json={"theme": "light"})
        self.client.post("/api/session/logout")

        self.client.post(
            "/api/session/login",
            json={"email": "otherqa@example.com", "password": "StrongPass123"},
        )
        self.assertEqual((self.client.get("/api/profile/theme").get_json() or {}).get("theme"), "dark")
        self.client.put("/api/profile/theme", json={"theme": "dark"})
        self.client.post("/api/session/logout")

        self.client.post(
            "/api/session/login",
            json={"email": "persistqa@example.com", "password": "StrongPass123"},
        )
        self.assertEqual((self.client.get("/api/profile/theme").get_json() or {}).get("theme"), "light")


class ThemeLoadCorrectModeQaTests(unittest.TestCase):
    """QA: pages and APIs load the saved (or default) theme for the signed-in user."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.profiles = FakeUserProfilesCollection()
        self.app = create_app(
            users_collection=self.users,
            user_profiles_collection=self.profiles,
            learning_modules_collection=FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES),
        )
        self.client = self.app.test_client()

    def test_new_user_defaults_to_dark_until_changed(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "defaultqa",
                "email": "defaultqa@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "defaultqa@example.com", "password": "StrongPass123"},
        )
        self.assertEqual((self.client.get("/api/profile/theme").get_json() or {}).get("theme"), "dark")

    def test_student_home_reflects_saved_light_mode(self):
        self._register_student("studentqa@example.com", "studentqa")
        self.client.post(
            "/api/session/login",
            json={"email": "studentqa@example.com", "password": "StrongPass123"},
        )
        self.client.put("/api/profile/theme", json={"theme": "light"})

        home = self.client.get("/api/student/home")
        self.assertEqual(home.status_code, 200)
        profile = (home.get_json() or {}).get("profile") or {}
        self.assertEqual(profile.get("theme"), "light")

    def test_admin_dashboard_payload_reflects_saved_theme(self):
        self.users.insert_one(
            {
                "userName": "adminqa",
                "email": "adminqa@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "adminqa@example.com", "password": "StrongPass123"},
        )
        self.client.put("/api/profile/theme", json={"theme": "light"})
        dash = self.client.get("/api/dashboard")
        self.assertEqual(dash.status_code, 200)
        profile = (dash.get_json() or {}).get("profile") or {}
        self.assertEqual(profile.get("theme"), "light")

    def test_get_theme_sets_cookie_matching_saved_mode(self):
        self._register_student("cookieqa@example.com", "cookieqa")
        self.client.post(
            "/api/session/login",
            json={"email": "cookieqa@example.com", "password": "StrongPass123"},
        )
        get_resp = self.client.get("/api/profile/theme")
        self.assertEqual(_cookie_theme(get_resp.headers.get("Set-Cookie", "")), "dark")

        self.client.put("/api/profile/theme", json={"theme": "light"})
        get_after = self.client.get("/api/profile/theme")
        self.assertEqual((get_after.get_json() or {}).get("theme"), "light")
        self.assertEqual(_cookie_theme(get_after.headers.get("Set-Cookie", "")), "light")

    def test_login_page_includes_theme_toggle_and_scripts(self):
        page = self.client.get("/login")
        self.assertEqual(page.status_code, 200)
        body = page.data
        self.assertIn(b"syncit-theme-checkbox", body)
        self.assertIn(b"syncit.css", body)
        self.assertIn(b"syncit_theme", body)
        self.assertIn(b"cookie.match", body)

    def test_student_dashboard_html_includes_theme_toggle(self):
        self._register_student("dashqa@example.com", "dashqa")
        self.client.post(
            "/api/session/login",
            json={"email": "dashqa@example.com", "password": "StrongPass123"},
        )
        page = self.client.get("/dashboard/student")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"syncit-theme-checkbox", page.data)
        self.assertIn(b"syncit.css", page.data)

    def test_theme_stylesheet_and_inline_persistence(self):
        css = self.client.get("/static/syncit-theme.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn(b"syncit-theme-toggle-label", css.data)

        page = self.client.get("/login")
        self.assertIn(b"/api/profile/theme", page.data)
        self.assertIn(b"loadThemeFromServer", page.data)
        self.assertIn(b"localStorage", page.data)

    def test_theme_normalization_helpers(self):
        self.assertIsNone(normalize_theme("sepia"))
        self.assertEqual(normalize_theme(" Light "), "light")
        self.assertEqual(theme_from_profile({"theme": "light"}), "light")
        self.assertEqual(theme_from_profile({}), DEFAULT_THEME)

    def _register_student(self, email: str, user_name: str) -> None:
        self.client.post(
            "/api/users",
            json={
                "userName": user_name,
                "email": email,
                "password": "StrongPass123",
            },
        )


if __name__ == "__main__":
    unittest.main()
