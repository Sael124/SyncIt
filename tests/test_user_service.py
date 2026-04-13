import unittest

from user_service import create_user, delete_user, get_user, hash_password, update_user
from tests.fake_collection import FakeUsersCollection


class UserServiceTests(unittest.TestCase):
    def setUp(self):
        self.users_collection = FakeUsersCollection()

    def test_create_user_hashes_password_and_sets_default_role(self):
        result = create_user(
            self.users_collection,
            {
                "fullName": "Dana Cohen",
                "email": "dana@example.com",
                "password": "MySecret123",
            },
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 201)
        self.assertEqual(result["data"]["role"], "user")
        self.assertEqual(result["data"]["passwordHash"], hash_password("MySecret123"))
        self.assertNotEqual(result["data"]["passwordHash"], "MySecret123")

    def test_create_user_returns_duplicate_email_error(self):
        payload = {
            "fullName": "Dana Cohen",
            "email": "dana@example.com",
            "password": "MySecret123",
        }
        create_user(self.users_collection, payload)
        result = create_user(self.users_collection, payload)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 409)

    def test_get_user_by_email_returns_saved_data(self):
        created = create_user(
            self.users_collection,
            {
                "fullName": "Noa Levi",
                "email": "noa@example.com",
                "password": "Password123",
            },
        )

        fetched = get_user(
            self.users_collection,
            user_id=None,
            email=created["data"]["email"],
        )

        self.assertTrue(fetched["ok"])
        self.assertEqual(fetched["data"]["email"], "noa@example.com")
        self.assertEqual(fetched["data"]["role"], "user")

    def test_update_user_updates_role_and_name(self):
        created = create_user(
            self.users_collection,
            {
                "fullName": "Yuval Levi",
                "email": "yuval@example.com",
                "password": "Password123",
            },
        )

        result = update_user(
            self.users_collection,
            user_id=created["data"]["id"],
            payload={"fullName": "Yuval L.", "role": "admin"},
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["fullName"], "Yuval L.")
        self.assertEqual(result["data"]["role"], "admin")

    def test_delete_user_removes_record(self):
        created = create_user(
            self.users_collection,
            {
                "fullName": "Gal Bar",
                "email": "gal@example.com",
                "password": "Password123",
            },
        )

        deleted = delete_user(self.users_collection, created["data"]["id"])
        self.assertTrue(deleted["ok"])

        fetched = get_user(self.users_collection, user_id=created["data"]["id"], email=None)
        self.assertFalse(fetched["ok"])
        self.assertEqual(fetched["status"], 404)


if __name__ == "__main__":
    unittest.main()
