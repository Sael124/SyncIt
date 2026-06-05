"""
QA — student notifications center (BSPMT3-339..345).
"""

from __future__ import annotations

import unittest

from app import create_app
from app_core.enrollment_service import notify_students_new_course
from app_core.user_service import hash_password

from tests.fake_collection import FakeUsersCollection


class StudentNotificationsQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def _seed_student(self, email: str = "note-stu@example.com"):
        self.users.insert_one(
            {
                "userName": "notestu",
                "email": email,
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
                "enrolledModules": [],
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": email, "password": "StrongPass123"},
        )

    def test_notification_panel_includes_mark_all_and_status_ui(self):
        self._seed_student()
        page = self.client.get("/learning-modules")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("syncit-notification-mark-all", html)
        self.assertIn("Mark all as read", html)
        self.assertIn("api/student/notifications/read-all", html)
        self.assertIn("syncit-notification-status", html)  # created in notification center script

    def test_notifications_api_returns_read_state_and_href(self):
        self._seed_student()
        notify_students_new_course(
            self.users,
            module_id="git-basics",
            title="Git basics",
            description="New module",
        )
        res = self.client.get("/api/student/notifications")
        self.assertEqual(res.status_code, 200)
        body = res.get_json() or {}
        self.assertIn("unreadCount", body)
        self.assertGreaterEqual(body.get("unreadCount"), 1)
        notes = body.get("notifications") or []
        self.assertTrue(notes)
        first = notes[0]
        self.assertIn("read", first)
        self.assertFalse(first.get("read"))
        self.assertIn("href", first)
        self.assertIn("/available-courses", first["href"])

    def test_mark_single_notification_read(self):
        self._seed_student()
        notify_students_new_course(
            self.users,
            module_id="solo-read",
            title="Solo",
            description="",
        )
        listed = self.client.get("/api/student/notifications").get_json() or {}
        note_id = (listed.get("notifications") or [{}])[0].get("id")
        self.assertTrue(note_id)
        mark = self.client.post(f"/api/student/notifications/{note_id}/read")
        self.assertEqual(mark.status_code, 200)
        refreshed = self.client.get("/api/student/notifications").get_json() or {}
        self.assertEqual(refreshed.get("unreadCount"), 0)
        self.assertTrue((refreshed.get("notifications") or [{}])[0].get("read"))

    def test_mark_all_notifications_read(self):
        self._seed_student()
        notify_students_new_course(self.users, module_id="bulk-a", title="A", description="")
        notify_students_new_course(self.users, module_id="bulk-b", title="B", description="")
        before = self.client.get("/api/student/notifications").get_json() or {}
        self.assertGreaterEqual(before.get("unreadCount"), 1)
        mark_all = self.client.post("/api/student/notifications/read-all")
        self.assertEqual(mark_all.status_code, 200)
        after = self.client.get("/api/student/notifications").get_json() or {}
        self.assertEqual(after.get("unreadCount"), 0)
        self.assertTrue(all(n.get("read") for n in after.get("notifications") or []))

    def test_enrollment_approved_notification_links_to_learn_module(self):
        self._seed_student()
        from app_core.enrollment_service import review_enrollment_request, request_course_enrollment

        request_course_enrollment(
            self.users,
            user_email="note-stu@example.com",
            module_id="approved-mod",
        )
        user = self.users.find_one({"email": "note-stu@example.com"}) or {}
        review_enrollment_request(
            self.users,
            user_id=str(user["_id"]),
            module_id="approved-mod",
            approve=True,
            reviewer_email="admin@example.com",
        )
        body = self.client.get("/api/student/notifications").get_json() or {}
        approved = next(
            (n for n in body.get("notifications") or [] if n.get("type") == "enrollment_approved"),
            None,
        )
        self.assertIsNotNone(approved)
        self.assertIn("/learn/approved-mod", approved.get("href") or "")


if __name__ == "__main__":
    unittest.main()
