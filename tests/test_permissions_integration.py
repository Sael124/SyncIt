import os
import unittest
import uuid

from pymongo import MongoClient
from pymongo.errors import PyMongoError

import setup_sincit_db
from app import create_app
from app_core.db import MongoConnectionManager, USER_ROLES_COLLECTION, USERS_COLLECTION


class PermissionsIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        cls.db_name = f"SincIt_perm_integration_{uuid.uuid4().hex[:10]}"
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

    def setUp(self):
        self.http = self.app.test_client()

    def _login_admin(self):
        res = self.http.post(
            "/api/session/login",
            json={
                "email": setup_sincit_db.DEFAULT_ADMIN_EMAIL,
                "password": setup_sincit_db.DEFAULT_ADMIN_PASSWORD,
            },
        )
        self.assertEqual(res.status_code, 200)

    def test_student_is_forbidden_from_admin_users_endpoints(self):
        email = f"perm-student-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "permstudent", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)

        login = self.http.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
        self.assertEqual(login.status_code, 200)

        users_get = self.http.get("/api/admin/users")
        self.assertEqual(users_get.status_code, 403)
        users_post = self.http.post(
            "/api/admin/users",
            json={
                "email": f"blocked-{uuid.uuid4().hex[:6]}@example.com",
                "name": "Blocked",
                "role": "student",
                "password": "Blocked999!",
            },
        )
        self.assertEqual(users_post.status_code, 403)

    def test_admin_can_read_and_create_users_via_admin_endpoint(self):
        self._login_admin()

        before = self.http.get("/api/admin/users")
        self.assertEqual(before.status_code, 200)
        before_total = ((before.get_json() or {}).get("summary") or {}).get("total", 0)

        new_email = f"perm-admin-create-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/admin/users",
            json={
                "email": new_email,
                "name": "Perm Admin Create",
                "role": "student",
                "password": "StrongPass123",
            },
        )
        self.assertEqual(created.status_code, 201)

        after = self.http.get("/api/admin/users")
        self.assertEqual(after.status_code, 200)
        after_total = ((after.get_json() or {}).get("summary") or {}).get("total", 0)
        self.assertGreaterEqual(after_total, before_total + 1)

    def test_role_change_reflects_in_permissions_after_relogin(self):
        email = f"perm-relogin-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "permrelogin", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)
        user = self.db[USERS_COLLECTION].find_one({"email": email})
        self.assertIsNotNone(user)

        login_student = self.http.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
        self.assertEqual(login_student.status_code, 200)
        forbidden = self.http.get("/api/admin/users")
        self.assertEqual(forbidden.status_code, 403)
        self.http.post("/api/session/logout")

        self._login_admin()
        promoted = self.http.put(f"/api/users/{str(user['_id'])}", json={"role": "admin"})
        self.assertEqual(promoted.status_code, 200)
        self.http.post("/api/session/logout")

        login_admin = self.http.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
        self.assertEqual(login_admin.status_code, 200)
        users_get = self.http.get("/api/admin/users")
        self.assertEqual(users_get.status_code, 200)

        mapping = self.db[USER_ROLES_COLLECTION].find_one({"userId": user["_id"], "roleKey": "admin"})
        self.assertIsNotNone(mapping)


if __name__ == "__main__":
    unittest.main()
