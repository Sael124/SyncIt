import unittest

from app_core.nav_context import build_syncit_nav, resolve_active_nav


class NavContextTests(unittest.TestCase):
    def test_resolve_student_endpoints(self):
        self.assertEqual(
            resolve_active_nav("dashboard_student", role_key="student"),
            "home",
        )
        self.assertEqual(
            resolve_active_nav("student_module_page", role_key="student"),
            "modules",
        )
        self.assertEqual(
            resolve_active_nav("student_quiz_results_list_page", role_key="student"),
            "grades",
        )
        self.assertEqual(
            resolve_active_nav(
                "dashboard_student",
                role_key="student",
                profile_query=True,
            ),
            "profile",
        )

    def test_resolve_admin_endpoints(self):
        self.assertEqual(
            resolve_active_nav("dashboard_admin", role_key="admin"),
            "home",
        )

    def test_student_nav_items(self):
        def fake_url_for(endpoint, **kwargs):
            return f"/{endpoint}"

        nav = build_syncit_nav(
            role_key="student",
            active_nav="modules",
            url_for=fake_url_for,
            has_users_read=False,
        )
        self.assertIsNotNone(nav)
        assert nav is not None
        self.assertEqual(nav["portal_title"], "My Learning")
        labels = [i["label"] for i in nav["nav_items"]]
        self.assertEqual(
            labels,
            ["Dashboard", "Modules", "Quiz results", "Profile"],
        )
        modules = next(i for i in nav["nav_items"] if i["id"] == "modules")
        self.assertTrue(modules["active"])

    def test_admin_nav_respects_users_read(self):
        def fake_url_for(endpoint, **kwargs):
            return f"/{endpoint}"

        without_users = build_syncit_nav(
            role_key="admin",
            active_nav="home",
            url_for=fake_url_for,
            has_users_read=False,
        )
        assert without_users is not None
        self.assertEqual(len(without_users["nav_items"]), 3)

        with_users = build_syncit_nav(
            role_key="admin",
            active_nav="home",
            url_for=fake_url_for,
            has_users_read=True,
        )
        assert with_users is not None
        self.assertEqual(len(with_users["nav_items"]), 4)
        self.assertEqual(with_users["nav_items"][-1]["label"], "Registered Users")
