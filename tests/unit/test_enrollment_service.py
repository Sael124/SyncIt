import unittest

from app_core.enrollment_service import (
    NOTIFICATION_ENROLLMENT_APPROVED,
    NOTIFICATION_LINK_AVAILABLE_COURSES,
    NOTIFICATION_LINK_LEARN_MODULE,
    NOTIFICATION_NEW_COURSE,
    list_student_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    notification_link_hint,
    notify_students_new_course,
    request_course_enrollment,
    review_enrollment_request,
    should_notify_catalog_course,
)
from app_core.user_service import hash_password, is_student_enrolled_in_module
from tests.fake_collection import FakeUsersCollection


class EnrollmentServiceTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.users.insert_one(
            {
                "userName": "student1",
                "email": "student1@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
                "enrolledModules": [],
            }
        )

    def test_should_notify_when_course_becomes_active(self):
        self.assertTrue(should_notify_catalog_course(previous_status="draft", next_status="active"))
        self.assertFalse(should_notify_catalog_course(previous_status="active", next_status="active"))

    def test_request_and_approve_enrollment(self):
        request = request_course_enrollment(
            self.users,
            user_email="student1@example.com",
            module_id="new-course",
        )
        self.assertTrue(request["ok"])
        self.assertEqual(request["data"]["requestStatus"], "pending")

        user = self.users.find_one({"email": "student1@example.com"}) or {}
        user_id = str(user["_id"])
        approved = review_enrollment_request(
            self.users,
            user_id=user_id,
            module_id="new-course",
            approve=True,
            reviewer_email="admin@example.com",
        )
        self.assertTrue(approved["ok"])
        refreshed = self.users.find_one({"email": "student1@example.com"}) or {}
        self.assertTrue(is_student_enrolled_in_module(refreshed, "new-course"))
        notifications = refreshed.get("notifications") or []
        self.assertTrue(any(n.get("type") == "enrollment_approved" for n in notifications))

    def test_notify_students_new_course_adds_notification(self):
        self.users.insert_one(
            {
                "userName": "student2",
                "email": "student2@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
                "enrolledModules": [],
            }
        )
        count = notify_students_new_course(
            self.users,
            module_id="fresh-course",
            title="Fresh Course",
            description="Brand new",
        )
        self.assertEqual(count, 2)
        user = self.users.find_one({"email": "student1@example.com"}) or {}
        notes = user.get("notifications") or []
        self.assertTrue(any(n.get("type") == "new_course" and n.get("moduleId") == "fresh-course" for n in notes))

    def test_mark_notification_read_updates_single_row(self):
        notify_students_new_course(
            self.users,
            module_id="read-one",
            title="Read One",
            description="",
        )
        user = self.users.find_one({"email": "student1@example.com"}) or {}
        note_id = (user.get("notifications") or [{}])[0].get("id")
        self.assertTrue(note_id)
        result = mark_notification_read(
            self.users,
            user_email="student1@example.com",
            notification_id=note_id,
        )
        self.assertTrue(result["ok"])
        refreshed = self.users.find_one({"email": "student1@example.com"}) or {}
        rows = list_student_notifications(refreshed)
        self.assertTrue(all(row.get("read") for row in rows))

    def test_mark_all_notifications_read(self):
        notify_students_new_course(
            self.users,
            module_id="read-all-a",
            title="A",
            description="",
        )
        notify_students_new_course(
            self.users,
            module_id="read-all-b",
            title="B",
            description="",
        )
        result = mark_all_notifications_read(self.users, user_email="student1@example.com")
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["data"]["marked"], 1)
        refreshed = self.users.find_one({"email": "student1@example.com"}) or {}
        rows = list_student_notifications(refreshed)
        self.assertTrue(rows)
        self.assertTrue(all(row.get("read") for row in rows))

    def test_notification_link_hint(self):
        self.assertEqual(
            notification_link_hint({"type": NOTIFICATION_NEW_COURSE, "moduleId": "x"}),
            NOTIFICATION_LINK_AVAILABLE_COURSES,
        )
        self.assertEqual(
            notification_link_hint({"type": NOTIFICATION_ENROLLMENT_APPROVED, "moduleId": "devops-intro"}),
            NOTIFICATION_LINK_LEARN_MODULE,
        )


if __name__ == "__main__":
    unittest.main()
