import os
import unittest
import uuid

from pymongo.errors import PyMongoError

import setup_sincit_db
from app_core.db import USERS_COLLECTION, create_mongo_client
from app_core.db_schema import (
    ACCESS_ROLES_COLLECTION,
    CORE_AUDIT_COLLECTION,
    CORE_PROFILES_COLLECTION,
    CORE_USERS_COLLECTION,
    LMS_HISTORY_COLLECTION,
    LMS_MODULES_COLLECTION,
    LMS_PROGRESS_COLLECTION,
    LMS_QUESTIONS_COLLECTION,
    LMS_QUIZZES_COLLECTION,
    LMS_CICD_SIMULATION_COLLECTION,
    collection_count,
)


class RbacSchemaIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db_name = f"SincIt_integration_{uuid.uuid4().hex[:10]}"
        cls.client = create_mongo_client(server_selection_timeout_ms=1500)
        try:
            cls.client.admin.command("ping")
        except PyMongoError as exc:
            cls.client.close()
            raise unittest.SkipTest(f"MongoDB is not reachable for integration tests: {exc}")

        cls.prev_db_name = os.environ.get("DATABASE_NAME")
        os.environ["DATABASE_NAME"] = cls.db_name
        setup_sincit_db.main()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client.drop_database(cls.db_name)
            cls.client.close()
        finally:
            if cls.prev_db_name is None:
                os.environ.pop("DATABASE_NAME", None)
            else:
                os.environ["DATABASE_NAME"] = cls.prev_db_name

    def setUp(self):
        self.db = self.client[self.db_name]

    def test_grouped_collections_exist(self):
        names = set(self.db.list_collection_names())
        expected = {
            CORE_USERS_COLLECTION,
            CORE_PROFILES_COLLECTION,
            CORE_AUDIT_COLLECTION,
            ACCESS_ROLES_COLLECTION,
            LMS_MODULES_COLLECTION,
            LMS_QUESTIONS_COLLECTION,
            LMS_PROGRESS_COLLECTION,
            LMS_QUIZZES_COLLECTION,
            LMS_HISTORY_COLLECTION,
            LMS_CICD_SIMULATION_COLLECTION,
        }
        self.assertTrue(expected.issubset(names), f"missing: {expected - names}")
        self.assertEqual(collection_count(), 10)

    def test_seeded_roles_include_permission_keys(self):
        roles = list(self.db[ACCESS_ROLES_COLLECTION].find({}, {"_id": 0, "roleKey": 1, "permissionKeys": 1}))
        role_keys = {row.get("roleKey") for row in roles}
        self.assertIn("admin", role_keys)
        self.assertIn("student", role_keys)

        admin = self.db[ACCESS_ROLES_COLLECTION].find_one({"roleKey": "admin"})
        student = self.db[ACCESS_ROLES_COLLECTION].find_one({"roleKey": "student"})
        self.assertIn("users.read", admin.get("permissionKeys") or [])
        self.assertIn("dashboard.view_student", student.get("permissionKeys") or [])

    def test_initial_admin_user_has_admin_role_on_account(self):
        admin_user = self.db[USERS_COLLECTION].find_one({"email": setup_sincit_db.DEFAULT_ADMIN_EMAIL})
        self.assertIsNotNone(admin_user)
        self.assertEqual(admin_user.get("role"), "admin")


if __name__ == "__main__":
    unittest.main()
