import unittest

from app import create_app
from tests.fake_collection import FakeLearningModulesCollection, FakeUserProfilesCollection, FakeUsersCollection
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES


class ThemePreferenceApiTests(unittest.TestCase):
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
                "userName": "themeuser",
                "email": "themeuser@example.com",
                "password": "StrongPass123",
            },
        )

    def _login(self):
        return self.client.post(
            "/api/session/login",
            json={"email": "themeuser@example.com", "password": "StrongPass123"},
        )

    def test_login_returns_saved_theme(self):
        from bson import ObjectId

        self._login()
        self.client.put("/api/profile/theme", json={"theme": "light"})
        self.client.post("/api/session/logout")
        response = self._login()
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        self.assertEqual(body.get("theme"), "light")
        self.assertIn("syncit_theme=light", response.headers.get("Set-Cookie", ""))

    def test_put_and_get_theme_persists_on_profile(self):
        self._login()
        put_resp = self.client.put("/api/profile/theme", json={"theme": "light"})
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual((put_resp.get_json() or {}).get("theme"), "light")

        get_resp = self.client.get("/api/profile/theme")
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual((get_resp.get_json() or {}).get("theme"), "light")

        uid = self.users.id_for_email("themeuser@example.com")
        from bson import ObjectId

        prof = self.profiles.find_one({"userId": ObjectId(uid)})
        self.assertEqual(prof.get("theme"), "light")

    def test_theme_requires_authentication(self):
        response = self.client.get("/api/profile/theme")
        self.assertEqual(response.status_code, 401)

    def test_put_theme_rejects_invalid_value(self):
        self._login()
        response = self.client.put("/api/profile/theme", json={"theme": "sepia"})
        self.assertEqual(response.status_code, 400)

    def test_student_home_includes_profile_theme(self):
        self._login()
        self.client.put("/api/profile/theme", json={"theme": "light"})
        home = self.client.get("/api/student/home")
        self.assertEqual(home.status_code, 200)
        profile = (home.get_json() or {}).get("profile") or {}
        self.assertEqual(profile.get("theme"), "light")


if __name__ == "__main__":
    unittest.main()
