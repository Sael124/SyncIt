import unittest

from app_core.nav_context import build_syncit_nav, resolve_active_nav


class NavContextTests(unittest.TestCase):
    def test_resolve_student_endpoints(self):
        self.assertEqual(
            resolve_active_nav("dashboard_student", role_key="student"),
            "student_dashboard",
        )
        self.assertEqual(
            resolve_active_nav("student_learning_modules_page", role_key="student"),
            "student_modules",
        )
        self.assertEqual(
            resolve_active_nav("student_available_courses_page", role_key="student"),
            "student_courses",
        )
        self.assertEqual(
            resolve_active_nav("student_quiz_results_list_page", role_key="student"),
            "student_quizzes",
        )
        self.assertEqual(
            resolve_active_nav("student_module_page", role_key="student"),
            "student_modules",
        )
        self.assertEqual(
            resolve_active_nav("student_profile_page", role_key="student"),
            "student_settings",
        )
        self.assertEqual(
            resolve_active_nav("student_settings_page", role_key="student"),
            "student_settings",
        )
        self.assertEqual(
            resolve_active_nav(
                "dashboard_student",
                role_key="student",
                profile_query=True,
            ),
            "student_settings",
        )

    def test_resolve_admin_endpoints(self):
        self.assertEqual(
            resolve_active_nav("dashboard_admin", role_key="admin"),
            "admin_dashboard",
        )
        self.assertEqual(
            resolve_active_nav("admin_users_page", role_key="admin"),
            "admin_users",
        )
        self.assertEqual(
            resolve_active_nav("admin_student_analytics_page", role_key="admin"),
            "admin_analytics",
        )
        self.assertEqual(
            resolve_active_nav("admin_learning_modules_page", role_key="admin"),
            "admin_modules",
        )
        self.assertEqual(
            resolve_active_nav("admin_cicd_simulation_content_page", role_key="admin"),
            "admin_cicd_simulation",
        )

    def test_student_nav_items(self):
        def fake_url_for(endpoint, **kwargs):
            return f"/{endpoint}"

        nav = build_syncit_nav(
            role_key="student",
            active_nav="student_modules",
            url_for=fake_url_for,
            has_users_read=False,
        )
        self.assertEqual(nav["role"], "student")
        labels = [i["label"] for i in nav["items"]]
        self.assertEqual(
            labels,
            ["Dashboard", "My Learning", "Available courses", "Quiz results", "Settings"],
        )
        modules = next(i for i in nav["items"] if i["key"] == "student_modules")
        self.assertTrue(modules["active"])
        self.assertEqual(modules["href"], "/student_learning_modules_page")

    def test_admin_nav_items(self):
        def fake_url_for(endpoint, **kwargs):
            return f"/{endpoint}"

        nav = build_syncit_nav(
            role_key="admin",
            active_nav="admin_dashboard",
            url_for=fake_url_for,
            has_users_read=False,
        )
        self.assertEqual(nav["role"], "admin")
        labels = [i["label"] for i in nav["items"]]
        self.assertEqual(
            labels,
            [
                "Admin Portal",
                "Registered Users",
                "Student analytics",
                "Modules",
                "CI/CD Simulation",
            ],
        )
        self.assertEqual(len(nav["items"]), 5)
