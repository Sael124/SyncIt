import os
import unittest
import uuid

from pymongo import MongoClient
from pymongo.errors import PyMongoError

import setup_sincit_db
from app import create_app
from app_core.db import LEARNING_MODULES_COLLECTION, MongoConnectionManager


class ModulesIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        cls.db_name = f"SincIt_modules_integration_{uuid.uuid4().hex[:10]}"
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
        response = self.http.post(
            "/api/session/login",
            json={
                "email": setup_sincit_db.DEFAULT_ADMIN_EMAIL,
                "password": setup_sincit_db.DEFAULT_ADMIN_PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)

    def _register_and_login_student(self):
        email = f"mod-student-{uuid.uuid4().hex[:6]}@example.com"
        user_name = f"modstu{uuid.uuid4().hex[:6]}"
        created = self.http.post(
            "/api/users",
            json={"userName": user_name, "email": email, "password": "StrongPass123"},
        )
        self.assertEqual(created.status_code, 201)
        login = self.http.post("/api/session/login", json={"email": email, "password": "StrongPass123"})
        self.assertEqual(login.status_code, 200)
        return email

    def test_admin_module_update_is_visible_to_student_api(self):
        self._login_admin()
        updated_title = f"DevOps fundamentals integration {uuid.uuid4().hex[:5]}"
        updated_description = "Integration-updated description for modules flow."
        update_response = self.http.put(
            "/api/admin/modules/devops-intro",
            json={
                "title": updated_title,
                "description": updated_description,
                "status": "active",
                "isPublished": True,
                "order": 0,
                "sections": [
                    {
                        "sectionId": "devops-overview",
                        "title": "Overview",
                        "content": "Updated content from integration test.",
                        "order": 0,
                    }
                ],
            },
        )
        self.assertEqual(update_response.status_code, 200)
        self.http.post("/api/session/logout")

        self._register_and_login_student()
        details = self.http.get("/api/student/modules/devops-intro")
        self.assertEqual(details.status_code, 200)
        body = details.get_json() or {}
        self.assertEqual(body.get("title"), updated_title)
        self.assertEqual(body.get("description"), updated_description)
        self.assertEqual((body.get("sections") or [{}])[0].get("content"), "Updated content from integration test.")

        db_doc = self.db[LEARNING_MODULES_COLLECTION].find_one({"moduleId": "devops-intro"})
        self.assertIsNotNone(db_doc)
        self.assertEqual(db_doc.get("title"), updated_title)

    def test_student_cannot_update_module_via_admin_endpoint(self):
        self._register_and_login_student()
        response = self.http.put(
            "/api/admin/modules/devops-intro",
            json={"title": "Student should not update"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
