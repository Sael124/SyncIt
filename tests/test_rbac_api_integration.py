import os
import unittest
import uuid

from pymongo import MongoClient
from pymongo.errors import PyMongoError

import setup_sincit_db
from app import create_app
from app_core.db import MongoConnectionManager, USER_ROLES_COLLECTION, USERS_COLLECTION


class RbacApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        cls.db_name = f"SincIt_api_integration_{uuid.uuid4().hex[:10]}"
        cls.client = MongoClient(cls.mongo_uri, serverSelectionTimeoutMS=1500)
        try:
            cls.client.admin.command("ping")
        except PyMongoError as exc:
            cls.client.close()
            raise unittest.SkipTest(f"MongoDB is not reachable for integration tests: {exc}")

        cls.prev_db_name = os.environ.get("DATABASE_NAME")
        os.environ["DATABASE_NAME"] = cls.db_name
        setup_sincit_db.main()

        cls.app = create_app(db_manager=MongoConnectionManager(db_name=cls.db_name))
        cls.http = cls.app.test_client()
        cls.db = cls.client[cls.db_name]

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

    def _login_admin(self):
        response = self.http.post(
            "/api/session/login",
            json={
                "email": setup_sincit_db.DEFAULT_ADMIN_EMAIL,
                "password": setup_sincit_db.DEFAULT_ADMIN_PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)

    def test_registration_creates_student_user_roles_mapping(self):
        email = f"api-rbac-create-{uuid.uuid4().hex[:6]}@example.com"
        response = self.http.post(
            "/api/users",
            json={"userName": "apirbaccreate", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(response.status_code, 201)

        user = self.db[USERS_COLLECTION].find_one({"email": email})
        self.assertIsNotNone(user)

        link = self.db[USER_ROLES_COLLECTION].find_one({"userId": user["_id"], "roleKey": "student"})
        self.assertIsNotNone(link)

    def test_admin_update_user_role_refreshes_user_roles_mapping(self):
        email = f"api-rbac-update-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "apirbacupdate", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)
        user = self.db[USERS_COLLECTION].find_one({"email": email})
        self.assertIsNotNone(user)

        self._login_admin()
        updated = self.http.put(f"/api/users/{str(user['_id'])}", json={"role": "admin"})
        self.assertEqual(updated.status_code, 200)

        links = list(self.db[USER_ROLES_COLLECTION].find({"userId": user["_id"]}))
        role_keys = {row.get("roleKey") for row in links}
        self.assertEqual(role_keys, {"admin"})

    def test_admin_delete_user_removes_user_roles_mapping(self):
        email = f"api-rbac-delete-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "apirbacdelete", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)
        user = self.db[USERS_COLLECTION].find_one({"email": email})
        self.assertIsNotNone(user)

        self._login_admin()
        deleted = self.http.delete(f"/api/users/{str(user['_id'])}")
        self.assertEqual(deleted.status_code, 200)

        link = self.db[USER_ROLES_COLLECTION].find_one({"userId": user["_id"]})
        self.assertIsNone(link)

    def test_user_roles_mapping_keeps_audit_fields_across_create_and_update(self):
        email = f"api-rbac-audit-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "apirbacaudit", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)
        user = self.db[USERS_COLLECTION].find_one({"email": email})
        self.assertIsNotNone(user)

        initial_link = self.db[USER_ROLES_COLLECTION].find_one(
            {"userId": user["_id"], "roleKey": "student"}
        )
        self.assertIsNotNone(initial_link)
        self.assertEqual(initial_link.get("assignedBy"), "system-sync")
        self.assertIsNotNone(initial_link.get("createdAt"))
        self.assertIsNotNone(initial_link.get("updatedAt"))

        self._login_admin()
        updated = self.http.put(f"/api/users/{str(user['_id'])}", json={"role": "admin"})
        self.assertEqual(updated.status_code, 200)

        updated_link = self.db[USER_ROLES_COLLECTION].find_one({"userId": user["_id"], "roleKey": "admin"})
        self.assertIsNotNone(updated_link)
        self.assertEqual(updated_link.get("assignedBy"), "system-sync")
        self.assertIsNotNone(updated_link.get("createdAt"))
        self.assertIsNotNone(updated_link.get("updatedAt"))

    def test_admin_post_rejects_duplicate_email_in_real_db_flow(self):
        self._login_admin()
        email = f"api-rbac-dup-{uuid.uuid4().hex[:6]}@example.com"
        first = self.http.post(
            "/api/admin/users",
            json={
                "email": email,
                "name": "Dup One",
                "role": "student",
                "password": "StrongPass123",
            },
        )
        self.assertEqual(first.status_code, 201)
        second = self.http.post(
            "/api/admin/users",
            json={
                "email": email,
                "name": "Dup Two",
                "role": "student",
                "password": "StrongPass123",
            },
        )
        self.assertEqual(second.status_code, 409)

    def test_admin_update_rejects_invalid_role_in_real_db_flow(self):
        email = f"api-rbac-badrole-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "apibadrole", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)
        user = self.db[USERS_COLLECTION].find_one({"email": email})
        self.assertIsNotNone(user)

        self._login_admin()
        updated = self.http.put(f"/api/users/{str(user['_id'])}", json={"role": "teacher"})
        self.assertEqual(updated.status_code, 400)

    def test_admin_cannot_delete_own_account_in_real_db_flow(self):
        self._login_admin()
        admin_user = self.db[USERS_COLLECTION].find_one({"email": setup_sincit_db.DEFAULT_ADMIN_EMAIL})
        self.assertIsNotNone(admin_user)
        deleted = self.http.delete(f"/api/users/{str(admin_user['_id'])}")
        self.assertEqual(deleted.status_code, 403)


if __name__ == "__main__":
    unittest.main()
