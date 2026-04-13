import unittest

from user_service import create_user, get_user, hash_password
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


if __name__ == "__main__":
    unittest.main()
