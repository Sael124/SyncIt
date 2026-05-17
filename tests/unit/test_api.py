import unittest
from datetime import timedelta
from io import BytesIO
from typing import Optional

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from tests.fake_collection import FakeLearningModulesCollection, FakeUserProfilesCollection, FakeUsersCollection


def _u(name: str, email: str, pwd: str = "StrongPass123", user_name: Optional[str] = None) -> dict:
    un = user_name or email.split("@")[0].replace(".", "")[:20]
    if len(un) < 2:
        un = "u" + un
    return {"name": name, "userName": un, "email": email, "password": pwd}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.collection = FakeUsersCollection()
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.app = create_app(
            users_collection=self.collection,
            learning_modules_collection=self.modules,
        )
        self.client = self.app.test_client()

    def test_profile_photo_update_and_read(self):
        users = FakeUsersCollection()
        profiles = FakeUserProfilesCollection()
        app = create_app(
            users_collection=users,
            user_profiles_collection=profiles,
            learning_modules_collection=FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES),
        )
        client = app.test_client()
        client.post(
            "/api/users",
            json={
                "userName": "photostu",
                "email": "photo@example.com",
                "password": "StrongPass123",
            },
        )
        client.post("/api/session/login", json={"email": "photo@example.com", "password": "StrongPass123"})
        put_resp = client.put("/api/profile", json={"photoUrl": "https://example.com/photo.jpg"})
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual((put_resp.get_json() or {}).get("photoUrl"), "https://example.com/photo.jpg")

        home_resp = client.get("/api/student/home")
        self.assertEqual(home_resp.status_code, 200)
        profile = (home_resp.get_json() or {}).get("profile") or {}
        self.assertEqual(profile.get("photoUrl"), "https://example.com/photo.jpg")

    def test_profile_photo_rejects_invalid_url(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "badphoto",
                "email": "badphoto@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post("/api/session/login", json={"email": "badphoto@example.com", "password": "StrongPass123"})
        response = self.client.put("/api/profile", json={"photoUrl": "not-a-url"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("photoUrl", (response.get_json() or {}).get("error", ""))

    def test_profile_photo_upload_from_file(self):
        users = FakeUsersCollection()
        profiles = FakeUserProfilesCollection()
        app = create_app(
            users_collection=users,
            user_profiles_collection=profiles,
            learning_modules_collection=FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES),
        )
        client = app.test_client()
        client.post(
            "/api/users",
            json={
                "userName": "filestu",
                "email": "filephoto@example.com",
                "password": "StrongPass123",
            },
        )
        client.post("/api/session/login", json={"email": "filephoto@example.com", "password": "StrongPass123"})
        response = client.post(
            "/api/profile/photo",
            data={"photo": (BytesIO(b"\x89PNG\r\n\x1a\nfake"), "avatar.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        photo_url = (response.get_json() or {}).get("photoUrl") or ""
        self.assertTrue(photo_url.startswith("/static/uploads/profile_photos/"))
        self.assertTrue(photo_url.endswith(".png"))

    def test_profile_photo_upload_rejects_unsupported_extension(self):
        users = FakeUsersCollection()
        profiles = FakeUserProfilesCollection()
        app = create_app(
            users_collection=users,
            user_profiles_collection=profiles,
            learning_modules_collection=FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES),
        )
        client = app.test_client()
        client.post(
            "/api/users",
            json={
                "userName": "badfile",
                "email": "badfilephoto@example.com",
                "password": "StrongPass123",
            },
        )
        client.post("/api/session/login", json={"email": "badfilephoto@example.com", "password": "StrongPass123"})
        response = client.post(
            "/api/profile/photo",
            data={"photo": (BytesIO(b"hello"), "avatar.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("photo", ((response.get_json() or {}).get("error") or "").lower())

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
        self.assertIn("id", body)
        self.assertNotIn("fullName", body)
        self.assertEqual(body["email"], "maya@example.com")
        self.assertEqual(body["userName"], "maya_azulay")
        self.assertEqual(body["role"], "student")
        self.assertIn("passwordHash", body)

    def test_create_user_ignores_role_in_request_body(self):
        """Registration must not allow clients to pick a role; default is always student."""
        response = self.client.post(
            "/api/users",
            json={
                "userName": "roleignored",
                "email": "roleignored@example.com",
                "password": "StrongPass123",
                "role": "admin",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["role"], "student")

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
        self.assertIn("id", body)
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

    def test_create_user_rejects_short_password(self):
        response = self.client.post(
            "/api/users",
            json={
                "userName": "shortpwuser",
                "email": "shortpw@example.com",
                "password": "short",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json()["error"],
            "password must be at least 8 characters.",
        )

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
        self.assertIn(b"Log in", response.data)
        self.assertNotIn(b"Open dashboard", response.data)

    def test_register_page_contains_expected_copy(self):
        response = self.client.get("/register")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Register", response.data)
        self.assertIn(b"Create account", response.data)
        self.assertIn(b"Email", response.data)
        self.assertIn(b"Password", response.data)
        self.assertIn(b"Username", response.data)
        self.assertNotIn(b"Account type", response.data)
        self.assertNotIn(b"9-digit", response.data)
        self.assertIn(b"/api/users", response.data)
        self.assertIn(b"/login", response.data)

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
        self.assertIn("id", body)
        self.assertEqual(body["email"], "lior@example.com")
        self.assertEqual(body["userName"], "liorcohen")

    def test_update_and_delete_user_endpoints(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "opadmin",
                "email": "opadmin@example.com",
                "passwordHash": hash_password("OpAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "opadmin@example.com", "password": "OpAdmin999!"},
        )
        self.client.post("/api/users", json=_u("Roni Tal", "roni@example.com", user_name="ronital"))
        uid = self.collection.id_for_email("roni@example.com")

        update_response = self.client.put(
            f"/api/users/{uid}",
            json={"role": "admin"},
        )
        self.assertEqual(update_response.status_code, 200)
        body = update_response.get_json()
        self.assertIn("id", body)
        self.assertEqual(body["role"], "admin")

        delete_response = self.client.delete(f"/api/users/{uid}")
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.get_json(), {"deleted": True})

        get_response = self.client.get("/api/users?email=roni@example.com")
        self.assertEqual(get_response.status_code, 404)

    def test_update_user_rejects_invalid_role(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "roleadmin",
                "email": "roleadmin@example.com",
                "passwordHash": hash_password("RoleAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "roleadmin@example.com", "password": "RoleAdmin999!"},
        )
        self.client.post(
            "/api/users",
            json={
                "userName": "invalidroleu",
                "email": "invalidrole@example.com",
                "password": "StrongPass123",
            },
        )
        uid = self.collection.id_for_email("invalidrole@example.com")
        response = self.client.put(f"/api/users/{uid}", json={"role": "teacher"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json()["error"],
            "role must be admin or student.",
        )

    def test_login_page_served(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Log in", response.data)
        self.assertIn(b"/api/session/login", response.data)
        self.assertIn(b"syncit_theme", response.data)
        self.assertIn(b"syncit-theme-checkbox", response.data)
        self.assertIn(b"syncit.css", response.data)

    def test_theme_stylesheet_served(self):
        response = self.client.get("/static/syncit-theme.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"syncit-theme-toggle", response.data)
        self.assertIn(b"data-theme", response.data)

    def test_student_dashboard_includes_theme_toggle(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "themeuser",
                "email": "themeuser@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "themeuser@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/dashboard/student")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"syncit-theme-checkbox", response.data)
        self.assertIn(b"syncit.css", response.data)
        self.assertIn(b"syncit-app-nav", response.data)
        self.assertIn(b"My Learning", response.data)
        self.assertIn(b"Quiz results", response.data)
        self.assertIn(b'id="btn-logout"', response.data)

    def test_admin_dashboard_includes_role_nav(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "navadmin",
                "email": "navadmin@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "navadmin@example.com", "password": "AdminPass999!"},
        )
        response = self.client.get("/dashboard/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"syncit-app-nav", response.data)
        self.assertIn(b"Admin Portal", response.data)
        self.assertIn(b"Registered Users", response.data)
        self.assertIn(b'id="dash-logout"', response.data)

    def test_login_page_has_no_app_nav(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"syncit-app-nav", response.data)

    def test_login_normalizes_lecturer_to_admin(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "lectlogin",
                "email": "lectlogin@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "lecturer",
            }
        )
        response = self.client.post(
            "/api/session/login",
            json={"email": "lectlogin@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["role"], "admin")
        self.assertEqual(body["redirect"], "/dashboard/admin")

    def test_login_returns_role_and_redirect_for_student(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "logstudent",
                "email": "logstudent@example.com",
                "password": "StrongPass123",
            },
        )
        response = self.client.post(
            "/api/session/login",
            json={"email": "logstudent@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["role"], "student")
        self.assertEqual(body["redirect"], "/dashboard/student")

    def test_login_returns_redirect_for_admin(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "logadmin",
                "email": "logadmin@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        response = self.client.post(
            "/api/session/login",
            json={"email": "logadmin@example.com", "password": "AdminPass999!"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["role"], "admin")
        self.assertEqual(body["redirect"], "/dashboard/admin")

    def test_login_rejects_bad_credentials(self):
        response = self.client.post(
            "/api/session/login",
            json={"email": "nobody@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "invalid email or password.")

    def test_login_rejects_missing_email(self):
        response = self.client.post(
            "/api/session/login",
            json={"password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "email is required.")

    def test_login_rejects_missing_password(self):
        response = self.client.post(
            "/api/session/login",
            json={"email": "someone@example.com"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "password is required.")

    def test_login_rejects_invalid_email_format(self):
        response = self.client.post(
            "/api/session/login",
            json={"email": "not-an-email", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "email is invalid.")

    def test_login_rejects_wrong_password_for_existing_user(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "wrongpwuser",
                "email": "wrongpw@example.com",
                "password": "StrongPass123",
            },
        )
        response = self.client.post(
            "/api/session/login",
            json={"email": "wrongpw@example.com", "password": "DifferentPass999"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "invalid email or password.")

    def test_api_student_home_requires_login(self):
        response = self.client.get("/api/student/home")
        self.assertEqual(response.status_code, 401)

    def test_api_student_home_returns_dashboard_payload(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "stuhome",
                "email": "stuhome@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "stuhome@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/student/home")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn("profile", body)
        self.assertIn("stats", body)
        self.assertIn("learningModules", body)
        self.assertEqual(body["profile"]["email"], "stuhome@example.com")
        self.assertIn("history", body)
        self.assertIn("progress", body)
        self.assertIn("progressPercent", body)
        modules = body.get("learningModules") or []
        self.assertGreaterEqual(len(modules), 1)
        self.assertTrue(any(m.get("title") for m in modules))
        selectable = [m for m in modules if (m.get("status") or "").lower() != "soon"]
        self.assertGreaterEqual(len(selectable), 1)
        self.assertTrue(all((m.get("href") or "") not in ("", "#") for m in selectable))

    def test_api_student_home_forbidden_for_admin(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "admhome",
                "email": "admhome@example.com",
                "passwordHash": hash_password("AdmHome999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "admhome@example.com", "password": "AdmHome999!"},
        )
        response = self.client.get("/api/student/home")
        self.assertEqual(response.status_code, 403)

    def test_api_student_recent_modules_requires_login(self):
        response = self.client.get("/api/student/recent-modules")
        self.assertEqual(response.status_code, 401)

    def test_api_student_recent_modules_returns_newest_first(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "recentapi",
                "email": "recentapi@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "recentapi@example.com", "password": "StrongPass123"},
        )
        self.client.get("/learn/devops-intro")
        self.client.get("/learn/git-collab")
        self.client.get("/learn/devops-intro")
        response = self.client.get("/api/student/recent-modules")
        self.assertEqual(response.status_code, 200)
        rows = (response.get_json() or {}).get("recentModules") or []
        self.assertGreaterEqual(len(rows), 1)
        self.assertEqual(rows[0].get("moduleId"), "devops-intro")

    def test_api_student_modules_returns_dynamic_db_modules(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "dynmodstu",
                "email": "dynmodstu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dynmodstu@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/student/modules")
        self.assertEqual(response.status_code, 200)
        modules = (response.get_json() or {}).get("learningModules") or []
        self.assertGreaterEqual(len(modules), 1)
        self.assertTrue(any(m.get("id") == "devops-intro" for m in modules))

    def test_api_student_module_details_returns_sections(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "dynmoddetail",
                "email": "dynmoddetail@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dynmoddetail@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/student/modules/devops-intro")
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        self.assertEqual(body.get("id"), "devops-intro")
        self.assertGreaterEqual(len(body.get("sections") or []), 1)

    def test_admin_can_update_module_content(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "modeditadmin",
                "email": "modeditadmin@example.com",
                "passwordHash": hash_password("ModEdit999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modeditadmin@example.com", "password": "ModEdit999!"},
        )
        update_response = self.client.put(
            "/api/admin/modules/devops-intro",
            json={
                "title": "DevOps fundamentals edited",
                "description": "Edited module description.",
                "status": "active",
                "isPublished": True,
                "order": 0,
                "sections": [
                    {
                        "sectionId": "devops-overview",
                        "title": "Overview edited",
                        "content": "Edited section content.",
                        "order": 0,
                    }
                ],
            },
        )
        self.assertEqual(update_response.status_code, 200)
        body = update_response.get_json() or {}
        self.assertEqual(body.get("title"), "DevOps fundamentals edited")
        sections = body.get("sections") or []
        self.assertEqual(sections[0].get("content"), "Edited section content.")

        self.client.post("/api/session/logout")
        self.client.post(
            "/api/users",
            json={
                "userName": "modviewer",
                "email": "modviewer@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modviewer@example.com", "password": "StrongPass123"},
        )
        student_details = self.client.get("/api/student/modules/devops-intro")
        self.assertEqual(student_details.status_code, 200)
        student_body = student_details.get_json() or {}
        self.assertEqual(student_body.get("title"), "DevOps fundamentals edited")

    def test_student_cannot_update_modules(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "modstudent",
                "email": "modstudent@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modstudent@example.com", "password": "StrongPass123"},
        )
        response = self.client.put(
            "/api/admin/modules/devops-intro",
            json={"title": "Forbidden edit"},
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_modules_list_requires_authentication(self):
        response = self.client.get("/api/admin/modules")
        self.assertEqual(response.status_code, 401)

    def test_admin_modules_list_forbidden_for_student(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "modliststu",
                "email": "modliststu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modliststu@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/admin/modules")
        self.assertEqual(response.status_code, 403)

    def test_admin_modules_list_returns_modules_for_admin(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "modlistadmin",
                "email": "modlistadmin@example.com",
                "passwordHash": hash_password("ModList999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modlistadmin@example.com", "password": "ModList999!"},
        )
        response = self.client.get("/api/admin/modules")
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        modules = body.get("modules") or []
        self.assertGreaterEqual(len(modules), 1)
        ids = {m.get("id") or m.get("moduleId") for m in modules}
        self.assertIn("devops-intro", ids)

    def test_admin_module_update_rejects_invalid_sections(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "modvalidadmin",
                "email": "modvalidadmin@example.com",
                "passwordHash": hash_password("ModValid999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modvalidadmin@example.com", "password": "ModValid999!"},
        )
        response = self.client.put(
            "/api/admin/modules/devops-intro",
            json={"sections": [{"title": "Missing id/content/order"}]},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("sections", (response.get_json() or {}).get("error", "").lower())

    def test_learning_module_page_requires_authentication(self):
        response = self.client.get("/learn/devops-intro", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers.get("Location", ""))

    def test_learning_module_page_loads_for_student(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "modulestu",
                "email": "modulestu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modulestu@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/learn/devops-intro")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"DevOps fundamentals", response.data)
        self.assertIn(b"Sections", response.data)
        self.assertIn(b"Previous", response.data)
        self.assertIn(b"Next", response.data)
        # Built-in devops-intro first section title (was "Overview" in older seeds).
        self.assertIn(b"Why DevOps matters for you", response.data)
        self.assertIn(b"Practice questions", response.data)
        stored = self.collection.find_one({"email": "modulestu@example.com"}) or {}
        recent = stored.get("recentModules") or []
        self.assertGreaterEqual(len(recent), 1)
        self.assertEqual(recent[0].get("moduleId"), "devops-intro")

    def test_learning_module_page_redirects_admin_to_admin_dashboard(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "modadmin",
                "email": "modadmin@example.com",
                "passwordHash": hash_password("ModAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "modadmin@example.com", "password": "ModAdmin999!"},
        )
        response = self.client.get("/learn/devops-intro", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard/admin", response.headers.get("Location", ""))

    def test_quiz_results_list_page_requires_authentication(self):
        response = self.client.get("/quiz-results", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers.get("Location", ""))

    def test_quiz_results_list_page_loads_for_student(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "qrlistu",
                "email": "qrlist@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "qrlist@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/quiz-results")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Quiz results", response.data)

    def test_quiz_result_detail_page_loads_for_student(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "qrdetu",
                "email": "qrdet@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "qrdet@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/quiz-results/507f1f77bcf86cd799439011")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Quiz result", response.data)

    def test_quiz_results_list_page_redirects_admin_to_admin_dashboard(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "qradminx",
                "email": "qradminx@example.com",
                "passwordHash": hash_password("QrAdminx999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "qradminx@example.com", "password": "QrAdminx999!"},
        )
        response = self.client.get("/quiz-results", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard/admin", response.headers.get("Location", ""))

    def test_api_dashboard_requires_login(self):
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "authentication required.")

    def test_api_dashboard_for_student_session(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "dashapiu",
                "email": "dashapi@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dashapi@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn("welcomeText", body)
        self.assertIn("displayName", body)
        self.assertEqual(body.get("role"), "student")
        modules = body.get("modules") or []
        # Student home is the dashboard page; API does not link to the public "/" landing.
        self.assertEqual(modules, [])

    def test_api_dashboard_for_admin_has_no_duplicate_module_links(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "dashapia",
                "email": "dashapia@example.com",
                "passwordHash": hash_password("AdminDashApi999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dashapia@example.com", "password": "AdminDashApi999!"},
        )
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body.get("role"), "admin")
        self.assertEqual(body.get("modules") or [], [])

    def test_session_me_after_login(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "meuser",
                "email": "meuser@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "meuser@example.com", "password": "StrongPass123"},
        )
        me = self.client.get("/api/session/me")
        self.assertEqual(me.status_code, 200)
        body = me.get_json()
        self.assertTrue(body["authenticated"])
        self.assertEqual(body["role"], "student")
        self.assertEqual(body["email"], "meuser@example.com")

    def test_session_me_unauthenticated_returns_401(self):
        res = self.client.get("/api/session/me")
        self.assertEqual(res.status_code, 401)
        body = res.get_json()
        self.assertFalse(body["authenticated"])
        self.assertEqual(body["error"], "authentication required.")

    def test_session_me_rejects_stale_session_marker(self):
        with self.client.session_transaction() as sess:
            sess["email"] = "stale@example.com"
            sess["userName"] = "staleuser"
            sess["role"] = "student"
            sess["session_epoch"] = "old-epoch"
        res = self.client.get("/api/session/me")
        self.assertEqual(res.status_code, 401)
        body = res.get_json()
        self.assertFalse(body["authenticated"])
        self.assertEqual(body["error"], "authentication required.")

    def test_logout_invalidates_session(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "logoutu",
                "email": "logout@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "logout@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(self.client.get("/api/session/me").status_code, 200)
        self.client.post("/api/session/logout")
        self.assertEqual(self.client.get("/api/session/me").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/users").status_code, 401)

    def test_login_uses_browser_session_cookie_not_persistent(self):
        """Session must not be permanent so closing the browser drops the cookie (new visit = logged out)."""
        self.assertEqual(self.app.config["PERMANENT_SESSION_LIFETIME"], timedelta(hours=24))
        self.client.post(
            "/api/users",
            json={
                "userName": "sessperm",
                "email": "sessperm@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "sessperm@example.com", "password": "StrongPass123"},
        )
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.permanent)

    def test_login_remember_me_uses_persistent_session(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "rememberme",
                "email": "rememberme@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={
                "email": "rememberme@example.com",
                "password": "StrongPass123",
                "rememberMe": True,
            },
        )
        with self.client.session_transaction() as sess:
            self.assertTrue(sess.permanent)

    def test_dashboard_student_redirects_unauthenticated(self):
        response = self.client.get("/dashboard/student", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers.get("Location", ""))

    def test_create_user_ignores_unknown_account_type_public_signup_is_student(self):
        response = self.client.post(
            "/api/users",
            json={
                "userName": "badacct",
                "email": "badacct@example.com",
                "password": "StrongPass123",
                "accountType": "professor",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["role"], "student")

    def test_dashboard_lecturer_url_redirects_to_admin_dashboard(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "dashlect",
                "email": "dashlect@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "lecturer",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dashlect@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/dashboard/lecturer", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard/admin", response.headers.get("Location", ""))

    def test_lecturer_can_fetch_admin_users_list(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "lecapi",
                "email": "lecapi@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "lecturer",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "lecapi@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/admin/users")
        self.assertEqual(response.status_code, 200)
        self.assertIn("users", response.get_json())

    def test_dashboard_student_after_login(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "dashstu",
                "email": "dashstu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dashstu@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/dashboard/student")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"My dashboard", response.data)
        self.assertIn(b"Your statistics", response.data)

    def test_dashboard_admin_loads_for_admin_session(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "dashadm",
                "email": "dashadm@example.com",
                "passwordHash": hash_password("AdminDash999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dashadm@example.com", "password": "AdminDash999!"},
        )
        response = self.client.get("/dashboard/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Admin dashboard", response.data)

    def test_dashboard_admin_loads_for_lecturer_session(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "dashlec",
                "email": "dashlec@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "lecturer",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dashlec@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/dashboard/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Admin dashboard", response.data)

    def test_dashboard_admin_redirects_student_to_student_dashboard(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "notadmin",
                "email": "notadmin@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "notadmin@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/dashboard/admin", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard/student", response.headers.get("Location", ""))

    def test_admin_users_list_requires_authentication(self):
        response = self.client.get("/api/admin/users")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "authentication required.")

    def test_admin_users_list_forbidden_for_student(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "liststu",
                "email": "liststu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "liststu@example.com", "password": "StrongPass123"},
        )
        response = self.client.get("/api/admin/users")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["error"], "forbidden.")

    def test_admin_users_list_returns_registered_users(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "listadmin",
                "email": "listadmin@example.com",
                "passwordHash": hash_password("AdminList999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/users",
            json={
                "userName": "listpeer",
                "email": "listpeer@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "listadmin@example.com", "password": "AdminList999!"},
        )
        response = self.client.get("/api/admin/users")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn("users", body)
        self.assertIn("summary", body)
        self.assertEqual(body["summary"]["total"], 2)
        self.assertEqual(body["summary"]["admins"], 1)
        self.assertEqual(body["summary"]["students"], 1)
        emails = {u["email"] for u in body["users"]}
        self.assertIn("listadmin@example.com", emails)
        self.assertIn("listpeer@example.com", emails)
        for u in body["users"]:
            self.assertIn("id", u)
            self.assertIn("email", u)
            self.assertIn("userName", u)
            self.assertIn("role", u)
            self.assertIn("photoUrl", u)
            self.assertNotIn("passwordHash", u)

    def test_admin_users_list_includes_profile_photo_url_when_available(self):
        users = FakeUsersCollection()
        profiles = FakeUserProfilesCollection()
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        app = create_app(
            users_collection=users,
            user_profiles_collection=profiles,
            learning_modules_collection=modules,
        )
        client = app.test_client()

        from app_core.user_service import hash_password

        inserted = users.insert_one(
            {
                "userName": "photoadmin",
                "email": "photoadmin@example.com",
                "passwordHash": hash_password("PhotoAdmin999!"),
                "role": "admin",
            }
        )
        profiles.insert_one(
            {
                "userId": inserted.inserted_id,
                "displayName": "Photo Admin",
                "photoUrl": "https://example.com/admin-photo.png",
                "preferredLanguage": "en",
            }
        )
        client.post("/api/session/login", json={"email": "photoadmin@example.com", "password": "PhotoAdmin999!"})
        response = client.get("/api/admin/users")
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        listed = (body.get("users") or [])[0]
        self.assertEqual(listed.get("photoUrl"), "https://example.com/admin-photo.png")

    def test_student_cannot_put_or_delete_users(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "victimu",
                "email": "victim@example.com",
                "passwordHash": hash_password("Victim999!"),
                "role": "student",
            }
        )
        victim_id = self.collection.id_for_email("victim@example.com")
        self.client.post(
            "/api/users",
            json={
                "userName": "stustu",
                "email": "stustu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "stustu@example.com", "password": "StrongPass123"},
        )
        put_res = self.client.put(f"/api/users/{victim_id}", json={"role": "admin"})
        self.assertEqual(put_res.status_code, 403)
        del_res = self.client.delete(f"/api/users/{victim_id}")
        self.assertEqual(del_res.status_code, 403)

    def test_unauthenticated_put_and_delete_users(self):
        self.client.post("/api/users", json=_u("Lonely", "lonely@example.com", user_name="lonelyu"))
        uid = self.collection.id_for_email("lonely@example.com")
        put_res = self.client.put(f"/api/users/{uid}", json={"role": "admin"})
        self.assertEqual(put_res.status_code, 401)
        del_res = self.client.delete(f"/api/users/{uid}")
        self.assertEqual(del_res.status_code, 401)

    def test_admin_post_creates_user(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "postadmin",
                "email": "postadmin@example.com",
                "passwordHash": hash_password("PostAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "postadmin@example.com", "password": "PostAdmin999!"},
        )
        response = self.client.post(
            "/api/admin/users",
            json={
                "email": "createdbyadmin@example.com",
                "name": "Created User",
                "role": "student",
                "password": "Created999!",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["email"], "createdbyadmin@example.com")
        self.assertEqual(response.get_json()["role"], "student")

    def test_admin_post_rejects_duplicate_email(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "dupadmin",
                "email": "dupadmin@example.com",
                "passwordHash": hash_password("DupAdmin999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "dupadmin@example.com", "password": "DupAdmin999!"},
        )
        self.client.post(
            "/api/admin/users",
            json={
                "email": "dupnew@example.com",
                "name": "Dup New",
                "role": "student",
                "password": "DupNew999!",
            },
        )
        again = self.client.post(
            "/api/admin/users",
            json={
                "email": "dupnew@example.com",
                "name": "Dup Two",
                "role": "student",
                "password": "DupTwo999!",
            },
        )
        self.assertEqual(again.status_code, 409)

    def test_student_forbidden_admin_post_users(self):
        self.client.post(
            "/api/users",
            json={
                "userName": "poststu",
                "email": "poststu@example.com",
                "password": "StrongPass123",
            },
        )
        self.client.post(
            "/api/session/login",
            json={"email": "poststu@example.com", "password": "StrongPass123"},
        )
        response = self.client.post(
            "/api/admin/users",
            json={
                "email": "shouldfail@example.com",
                "name": "No",
                "role": "student",
                "password": "ShouldFail9!",
            },
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_delete_own_account(self):
        from app_core.user_service import hash_password

        self.collection.insert_one(
            {
                "userName": "selfdel",
                "email": "selfdel@example.com",
                "passwordHash": hash_password("SelfDel999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "selfdel@example.com", "password": "SelfDel999!"},
        )
        uid = self.collection.id_for_email("selfdel@example.com")
        response = self.client.delete(f"/api/users/{uid}")
        self.assertEqual(response.status_code, 403)
        self.assertIn("own account", response.get_json()["error"])


class FakeDbManager:
    def get_users_collection(self):
        raise ConnectionError("db unavailable")

    def get_learning_modules_collection(self):
        raise ConnectionError("db unavailable")

    def get_learning_questions_collection(self):
        raise ConnectionError("db unavailable")

    def get_learning_question_attempts_collection(self):
        raise ConnectionError("db unavailable")

    def get_learning_quiz_results_collection(self):
        raise ConnectionError("db unavailable")

    def get_learning_progress_collection(self):
        raise ConnectionError("db unavailable")

    def check_connection(self):
        return False

    def close(self):
        return None


class _ReachableMongoManager:
    """No live Mongo; create_app skips users collection; health uses check_connection only."""

    def get_users_collection(self):
        raise ConnectionError("not used in this unit test")

    def check_connection(self):
        return True

    def close(self):
        return None


class ApiHealthOkTests(unittest.TestCase):
    def test_health_db_returns_ok_when_manager_reports_reachable(self):
        app = create_app(db_manager=_ReachableMongoManager())
        client = app.test_client()
        response = client.get("/api/health/db")
        self.assertEqual(response.status_code, 200)
        body = response.get_json() or {}
        self.assertEqual(body.get("mongodb"), "reachable")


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

    def test_session_login_returns_503_when_db_unavailable(self):
        response = self.client.post(
            "/api/session/login",
            json={"email": "any@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 503)

    def test_admin_users_list_returns_503_when_db_unavailable(self):
        with self.client.session_transaction() as sess:
            sess["email"] = "admin@example.com"
            sess["role"] = "admin"
            sess["userName"] = "admin"
            sess["session_epoch"] = self.app.config.get("SESSION_EPOCH")
        response = self.client.get("/api/admin/users")
        self.assertEqual(response.status_code, 503)

    def test_admin_users_post_returns_503_when_db_unavailable(self):
        with self.client.session_transaction() as sess:
            sess["email"] = "admin@example.com"
            sess["role"] = "admin"
            sess["userName"] = "admin"
            sess["session_epoch"] = self.app.config.get("SESSION_EPOCH")
        response = self.client.post(
            "/api/admin/users",
            json={
                "email": "new503@example.com",
                "name": "New503",
                "role": "student",
                "password": "Password503!",
            },
        )
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
