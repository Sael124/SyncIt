import os
import unittest
import uuid

from pymongo import MongoClient
from pymongo.errors import PyMongoError

import setup_sincit_db
from app import create_app
from app_core.db import MongoConnectionManager


class AuthSessionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        cls.db_name = f"SincIt_auth_integration_{uuid.uuid4().hex[:10]}"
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

    def test_login_session_me_and_logout_flow(self):
        email = f"auth-flow-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "authflowuser", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)

        login = self.http.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
        self.assertEqual(login.status_code, 200)
        login_body = login.get_json() or {}
        self.assertEqual(login_body.get("role"), "student")

        me = self.http.get("/api/session/me")
        self.assertEqual(me.status_code, 200)
        me_body = me.get_json() or {}
        self.assertTrue(me_body.get("authenticated"))
        self.assertEqual(me_body.get("email"), email)

        logout = self.http.post("/api/session/logout")
        self.assertEqual(logout.status_code, 200)

        me_after_logout = self.http.get("/api/session/me")
        self.assertEqual(me_after_logout.status_code, 401)

    def test_session_epoch_rejects_stale_session(self):
        with self.http.session_transaction() as sess:
            sess["email"] = "stale@example.com"
            sess["userName"] = "stale"
            sess["role"] = "student"
            sess["session_epoch"] = "stale-session-epoch"

        me = self.http.get("/api/session/me")
        self.assertEqual(me.status_code, 401)
        body = me.get_json() or {}
        self.assertEqual(body.get("authenticated"), False)

    def test_login_rejects_invalid_password(self):
        email = f"auth-wrongpw-{uuid.uuid4().hex[:6]}@example.com"
        created = self.http.post(
            "/api/users",
            json={"userName": "authwrongpw", "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)

        login = self.http.post("/api/session/login", json={"email": email, "password": "WrongPass999"})
        self.assertEqual(login.status_code, 401)


if __name__ == "__main__":
    unittest.main()
