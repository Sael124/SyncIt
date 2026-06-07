"""
QA — dashboard top navigation: icons, active state, compact logout, routing.
"""

from __future__ import annotations

import unittest

from app import create_app
from app_core.user_service import hash_password

from tests.fake_collection import FakeUsersCollection


class DashboardNavQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def _seed_student(self):
        self.users.insert_one(
            {
                "userName": "navstu",
                "email": "navstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "navstu@example.com", "password": "StrongPass123"},
        )

    def _seed_admin(self):
        self.users.insert_one(
            {
                "userName": "navadm",
                "email": "navadm@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "navadm@example.com", "password": "AdminPass999!"},
        )

    def test_student_dashboard_has_icon_nav_and_compact_logout(self):
        self._seed_student()
        page = self.client.get("/dashboard/student")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("syncit-app-nav", html)
        self.assertIn("Modules", html)
        self.assertIn("syncit-app-nav--sidebar", html)
        self.assertIn("syncit-app-nav-logout", html)
        self.assertNotIn("syncit-register-submit syncit-student-logout", html)
        self.assertIn("is-active", html)
        self.assertIn('aria-current="page"', html)
        self.assertIn('href="/dashboard/student"', html)
        self.assertIn("syncit-notification-center", html)
        self.assertIn("syncit-notification-bell", html)
        self.assertIn("syncit-notification-panel", html)

    def test_admin_dashboard_has_icon_nav_and_page_links(self):
        self._seed_admin()
        page = self.client.get("/dashboard/admin")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("syncit-app-nav", html)
        self.assertIn('href="/admin/users"', html)
        self.assertIn('href="/admin/student-analytics"', html)
        self.assertIn('href="/admin/cicd-simulation/content"', html)
        self.assertIn("id=\"dash-logout\"", html)
        self.assertIn("syncit-app-nav--sidebar", html)
        self.assertIn("syncit-app-nav-logout", html)
        self.assertNotIn("#registered-users", html)

    def test_quiz_results_page_uses_shared_nav(self):
        self._seed_student()
        page = self.client.get("/quiz-results")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Quiz results", html)
        self.assertIn("syncit-app-nav", html)
        self.assertIn("/api/session/logout", html)
        self.assertIn("syncit-app-nav-logout", html)

    def test_logout_still_clears_session(self):
        self._seed_student()
        out = self.client.post("/api/session/logout")
        self.assertEqual(out.status_code, 200)
        me = self.client.get("/api/session/me")
        self.assertEqual(me.status_code, 401)

    def test_student_nav_uses_dedicated_routes_not_dashboard_hashes(self):
        """BSPMT3-296: top nav links route to separate pages, not # fragments."""
        self._seed_student()
        page = self.client.get("/dashboard/student")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('href="/learning-modules"', html)
        self.assertIn('href="/available-courses"', html)
        self.assertIn('href="/quiz-results"', html)
        self.assertNotIn('href="/dashboard/student#', html)

    def test_student_learning_modules_page_has_nav_and_profile(self):
        self._seed_student()
        page = self.client.get("/learning-modules")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('href="/learning-modules"', html)
        self.assertIn('aria-current="page"', html)
        self.assertIn("dash-modules", html)
        self.assertIn("syncit-nav-user-card", html)
        self.assertIn('href="/settings"', html)
        self.assertIn("syncit.css?v=84", html)
        self.assertIn("syncit-student-shell--hub", html)
        self.assertIn("syncit-workspace-panel", html)
        self.assertIn("My learning", html)
        self.assertNotIn("dash-recent-modules", html)
        self.assertIn("SYNCIT_MODULES_BOOTSTRAP", html)

    def test_student_available_courses_page_has_nav_and_catalog(self):
        self._seed_student()
        page = self.client.get("/available-courses")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('href="/available-courses"', html)
        self.assertIn('aria-current="page"', html)
        self.assertIn("Available courses", html)
        self.assertIn('name="description"', html)
        self.assertIn("courses-search", html)
        self.assertIn("SYNCIT_COURSES_BOOTSTRAP", html)
        self.assertIn("/api/student/enrollments", html)

    def test_student_dashboard_omits_module_list(self):
        self._seed_student()
        page = self.client.get("/dashboard/student")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('href="/learning-modules"', html)
        self.assertNotIn('id="dash-module-toolbar"', html)
        self.assertNotIn('id="dash-modules"', html)
        self.assertNotIn('id="dash-recent-modules"', html)
        self.assertNotIn("Recently accessed", html)
        self.assertIn("Quick actions", html)
        self.assertIn("syncit-student-shell--hub", html)
        self.assertIn("My Learning", html)
        self.assertIn("SYNCIT_STUDENT_HOME_BOOTSTRAP", html)
        self.assertIn("syncit-nav-user-card", html)
        self.assertIn('href="/settings"', html)

    def test_student_settings_page_has_profile_and_password_sections(self):
        self._seed_student()
        page = self.client.get("/settings")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Settings", html)
        self.assertIn('id="student-profile-display-name"', html)
        self.assertIn('id="student-profile-photo-preview"', html)
        self.assertIn("Change password", html)
        self.assertIn('id="student-settings-password-editor"', html)
        self.assertIn('id="student-settings-password-form"', html)
        self.assertIn("Change photo", html)
        self.assertIn("Change name", html)
        self.assertIn('id="student-settings-current-password"', html)
        self.assertIn('id="student-settings-new-password"', html)
        self.assertIn("/api/profile/password", html)
        self.assertIn('href="/settings"', html)
        self.assertIn("Forgot your password?", html)
        self.assertIn('id="student-settings-password-editor" hidden', html)
        self.assertIn("syncit-settings-profile-banner", html)
        self.assertIn("syncit-settings-list", html)

    def test_student_profile_redirects_to_settings(self):
        self._seed_student()
        page = self.client.get("/profile", follow_redirects=False)
        self.assertEqual(page.status_code, 302)
        self.assertIn("/settings", page.headers.get("Location", ""))

    def test_student_settings_page_requires_authentication(self):
        page = self.client.get("/settings")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/login", page.headers.get("Location", ""))

    def test_admin_learning_modules_page_has_nav(self):
        self._seed_admin()
        page = self.client.get("/admin/learning-modules")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('href="/admin/learning-modules"', html)
        self.assertIn("admin-modules-list", html)
        self.assertIn("syncit.css?v=84", html)
        self.assertIn("syncit-admin-shell--hub", html)
        self.assertIn("syncit-workspace-panel", html)
        self.assertIn("Filter modules", html)
        self.assertIn("admin-enrollment-requests", html)
        self.assertIn("Enrollment requests", html)
        self.assertIn('data-module-status-filter="active"', html)

    def test_admin_dashboard_omits_modules_placeholder(self):
        self._seed_admin()
        page = self.client.get("/dashboard/admin")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertNotIn("admin-learning-modules", html)
        self.assertNotIn("Placeholder", html)
        self.assertIn('href="/admin/learning-modules"', html)
        self.assertIn("Add new course", html)
        self.assertIn('href="/admin/learning-modules/new"', html)

    def test_admin_learning_module_new_page_has_nav(self):
        self._seed_admin()
        page = self.client.get("/admin/learning-modules/new")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Add new course", html)
        self.assertIn('id="admin-module-new-form"', html)
        self.assertIn('href="/dashboard/admin"', html)

    def test_role_redirects_for_learning_modules_pages(self):
        self._seed_student()
        admin_page = self.client.get("/admin/learning-modules")
        self.assertEqual(admin_page.status_code, 302)
        self.assertIn("/learning-modules", admin_page.headers.get("Location", ""))

        self.client.post("/api/session/logout")
        self._seed_admin()
        student_page = self.client.get("/learning-modules")
        self.assertEqual(student_page.status_code, 302)
        self.assertIn("/admin/learning-modules", student_page.headers.get("Location", ""))

    def test_admin_users_page_has_nav_and_add_form(self):
        self._seed_admin()
        page = self.client.get("/admin/users")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('href="/admin/users"', html)
        self.assertIn('aria-current="page"', html)
        self.assertIn("admin-add-form", html)
        self.assertIn("registered-users", html)
        self.assertNotIn("admin-enrollment-requests", html)
        self.assertIn("<th>Photo</th>", html)
        self.assertIn("student-detail-dialog", html)
        self.assertIn("student-detail-name", html)
        self.assertIn("student-detail-modules", html)
        self.assertIn("student-detail-quiz-list", html)
        self.assertIn("admin-edit-user-dialog", html)
        self.assertIn("admin-edit-user-password", html)

    def test_admin_student_analytics_page_has_blank_diagram(self):
        self._seed_admin()
        page = self.client.get("/admin/student-analytics")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Student analytics", html)
        self.assertIn('href="/admin/student-analytics"', html)
        self.assertIn("admin-analytics-diagram", html)
        self.assertIn("admin-analytics-student-select", html)
        self.assertIn("admin-analytics-chart-panel", html)
        self.assertIn("syncit-analytics-arena", html)
        self.assertIn("syncit-chart-donut-host", html)
        self.assertIn("sl-profile-name", html)
        self.assertIn("sl-activity-bars", html)
        self.assertIn("student-detail-dialog", html)
        self.assertIn("student-detail-donut", html)
        self.assertNotIn("registered-users", html)
        self.assertNotIn('id="admin-add-form"', html)

    def test_student_cannot_access_admin_users_page(self):
        self._seed_student()
        page = self.client.get("/admin/users", follow_redirects=False)
        self.assertEqual(page.status_code, 302)
        self.assertIn("/dashboard/student", page.headers.get("Location", ""))
