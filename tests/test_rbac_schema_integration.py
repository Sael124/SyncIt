import os
import unittest
import uuid

from pymongo import MongoClient
from pymongo.errors import PyMongoError, WriteError

import setup_sincit_db
from app_core.db import (
    PERMISSIONS_COLLECTION,
    ROLE_PERMISSIONS_COLLECTION,
    ROLES_COLLECTION,
    USER_ROLES_COLLECTION,
    USERS_COLLECTION,
)


class RbacSchemaIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        cls.db_name = f"SincIt_integration_{uuid.uuid4().hex[:10]}"
        cls.client = MongoClient(cls.mongo_uri, serverSelectionTimeoutMS=1500)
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

    def test_rbac_collections_exist(self):
        names = set(self.db.list_collection_names())
        self.assertIn(USERS_COLLECTION, names)
        self.assertIn(ROLES_COLLECTION, names)
        self.assertIn(PERMISSIONS_COLLECTION, names)
        self.assertIn(USER_ROLES_COLLECTION, names)
        self.assertIn(ROLE_PERMISSIONS_COLLECTION, names)

    def test_seeded_roles_and_permissions(self):
        roles = list(self.db[ROLES_COLLECTION].find({}, {"_id": 0, "roleKey": 1}))
        role_keys = {row.get("roleKey") for row in roles}
        self.assertIn("admin", role_keys)
        self.assertIn("student", role_keys)

        perms = list(self.db[PERMISSIONS_COLLECTION].find({}, {"_id": 0, "permissionKey": 1}))
        perm_keys = {row.get("permissionKey") for row in perms}
        self.assertIn("dashboard.view_admin", perm_keys)
        self.assertIn("dashboard.view_student", perm_keys)
        self.assertIn("users.read", perm_keys)
        self.assertIn("users.write", perm_keys)
        self.assertIn("modules.view", perm_keys)
        self.assertIn("modules.navigate", perm_keys)

    def test_seeded_role_permission_relationships(self):
        admin_links = list(self.db[ROLE_PERMISSIONS_COLLECTION].find({"roleKey": "admin"}))
        student_links = list(self.db[ROLE_PERMISSIONS_COLLECTION].find({"roleKey": "student"}))
        self.assertGreaterEqual(len(admin_links), 4)
        self.assertGreaterEqual(len(student_links), 2)

    def test_initial_admin_user_has_user_role_mapping(self):
        admin_user = self.db[USERS_COLLECTION].find_one({"email": setup_sincit_db.DEFAULT_ADMIN_EMAIL})
        self.assertIsNotNone(admin_user)
        link = self.db[USER_ROLES_COLLECTION].find_one(
            {"userId": admin_user["_id"], "roleKey": "admin"}
        )
        self.assertIsNotNone(link)

    def test_user_roles_validator_rejects_invalid_role_key(self):
        admin_user = self.db[USERS_COLLECTION].find_one({"email": setup_sincit_db.DEFAULT_ADMIN_EMAIL})
        self.assertIsNotNone(admin_user)
        with self.assertRaises(WriteError):
            self.db[USER_ROLES_COLLECTION].insert_one(
                {"userId": admin_user["_id"], "roleKey": "invalid-role"}
            )


if __name__ == "__main__":
    unittest.main()
