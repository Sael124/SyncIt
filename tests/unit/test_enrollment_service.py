import unittest

from app_core.enrollment_service import (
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


if __name__ == "__main__":
    unittest.main()
