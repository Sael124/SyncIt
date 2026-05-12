"""
QA — entity creation and relationship integrity.

In-memory tests run in the default unit-test job. Mongo-backed tests run when ``RUN_ENTITY_QA=1``
and ``MONGO_URI`` are set (CI smoke job after ``setup_sincit_db.py``).
"""

from __future__ import annotations

import os
import unittest
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app_core.user_service import admin_create_user, create_user, delete_user

from tests.fake_collection import FakeUsersCollection


class FakeRolesCollection:
    def __init__(self, slugs):
        self._slugs = set(slugs)

    def count_documents(self, query: Optional[Dict[str, Any]] = None, limit: int = 0) -> int:
        slug = (query or {}).get("slug")
        return 1 if slug in self._slugs else 0


class FakeProfilesCollection:
    def __init__(self):
        self._docs: List[Dict[str, Any]] = []

    def insert_one(self, doc: Dict[str, Any]):
        row = dict(doc)
        row.setdefault("_id", ObjectId())
        self._docs.append(row)
        return SimpleNamespace(inserted_id=row["_id"])

    def find_one(self, query: Dict[str, Any]):
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return dict(doc)
        return None

    def delete_one(self, query: Dict[str, Any]):
        for i, doc in enumerate(self._docs):
            if all(doc.get(k) == v for k, v in query.items()):
                del self._docs[i]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    def count_documents(self, query: Dict[str, Any], limit: int = 0) -> int:
        return sum(1 for d in self._docs if all(d.get(k) == v for k, v in query.items()))


class InMemoryEntityIntegrityQATests(unittest.TestCase):
    """Relationship integrity using fakes (no MongoDB)."""

    def test_registration_creates_one_profile_per_user_with_matching_user_id(self):
        users = FakeUsersCollection()
        profiles = FakeProfilesCollection()
        roles = FakeRolesCollection({"student", "admin"})
        payload = {
            "userName": "qa_profile_user",
            "email": "qa_profile@example.com",
            "password": "StrongPass123",
            "name": "QA Display",
        }
        result = create_user(
            users,
            payload,
            profiles_collection=profiles,
            roles_collection=roles,
        )
        self.assertTrue(result["ok"], result)
        uid = result["data"]["id"]
        prof = profiles.find_one({"userId": ObjectId(uid)})
        self.assertIsNotNone(prof)
        self.assertEqual(str(prof["userId"]), uid)
        self.assertEqual(prof.get("displayName"), "QA Display")
        self.assertEqual(profiles.count_documents({}), 1)

    def test_delete_user_removes_linked_profile(self):
        users = FakeUsersCollection()
        profiles = FakeProfilesCollection()
        roles = FakeRolesCollection({"student", "admin"})
        result = create_user(
            users,
            {"userName": "qa_del_prof", "email": "qa_del_prof@example.com", "password": "StrongPass123"},
            profiles_collection=profiles,
            roles_collection=roles,
        )
        self.assertTrue(result["ok"])
        uid = result["data"]["id"]
        self.assertIsNotNone(profiles.find_one({"userId": ObjectId(uid)}))

        del_result = delete_user(users, uid, profiles_collection=profiles)
        self.assertTrue(del_result["ok"])
        self.assertIsNone(profiles.find_one({"userId": ObjectId(uid)}))

    def test_registration_rejected_when_student_role_missing_from_catalog(self):
        users = FakeUsersCollection()
        profiles = FakeProfilesCollection()
        roles = FakeRolesCollection(set())  # no slugs
        result = create_user(
            users,
            {"userName": "qa_norole", "email": "qa_norole@example.com", "password": "StrongPass123"},
            profiles_collection=profiles,
            roles_collection=roles,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)
        self.assertIn("catalog", (result.get("error") or "").lower())

    def test_admin_create_assigns_role_that_exists_in_catalog(self):
        users = FakeUsersCollection()
        profiles = FakeProfilesCollection()
        roles = FakeRolesCollection({"student", "admin"})
        result = admin_create_user(
            users,
            {
                "email": "qa_admin_created@example.com",
                "name": "Staff QA",
                "role": "student",
                "password": "AdminCreate123!",
                "userName": "qaadmcreated",
            },
            profiles_collection=profiles,
            roles_collection=roles,
        )
        self.assertTrue(result["ok"], result)
        uid = result["data"]["id"]
        prof = profiles.find_one({"userId": ObjectId(uid)})
        self.assertIsNotNone(prof)
        self.assertEqual(result["data"]["role"], "student")


@unittest.skipUnless(
    os.getenv("RUN_ENTITY_QA") == "1" and bool(os.getenv("MONGO_URI")),
    "Mongo entity QA — set RUN_ENTITY_QA=1 and MONGO_URI",
)
class MongoEntityIntegrityQATests(unittest.TestCase):
    """Integration checks against a real MongoDB (collections + validators from setup)."""

    @classmethod
    def setUpClass(cls):
        from app_core.db import MongoConnectionManager

        cls.manager = MongoConnectionManager()
        cls.users = cls.manager.get_users_collection()
        cls.profiles = cls.manager.get_user_profiles_collection()
        cls.roles = cls.manager.get_roles_collection()

    @classmethod
    def tearDownClass(cls):
        cls.manager.close()

    def _unique_email(self) -> str:
        return f"qa_ent_{uuid.uuid4().hex}@example.com"

    def test_live_registration_profile_links_to_user_and_role_in_catalog(self):
        email = self._unique_email()
        uname = f"qau_{uuid.uuid4().hex[:10]}"
        payload = {
            "userName": uname,
            "email": email,
            "password": "EntityQA_Test123!",
            "name": "Entity QA",
        }
        result = create_user(
            self.users,
            payload,
            profiles_collection=self.profiles,
            roles_collection=self.roles,
        )
        self.assertTrue(result["ok"], result)
        uid = result["data"]["id"]
        self.addCleanup(lambda: delete_user(self.users, uid, profiles_collection=self.profiles))

        user_doc = self.users.find_one({"_id": ObjectId(uid)})
        self.assertIsNotNone(user_doc)
        self.assertEqual(user_doc.get("role"), "student")
        self.assertIsNotNone(self.roles.find_one({"slug": user_doc["role"]}))

        prof = self.profiles.find_one({"userId": ObjectId(uid)})
        self.assertIsNotNone(prof)
        self.assertEqual(str(prof["userId"]), uid)

    def test_live_duplicate_profile_same_user_id_rejected_by_unique_index(self):
        email = self._unique_email()
        uname = f"qadup_{uuid.uuid4().hex[:10]}"
        result = create_user(
            self.users,
            {"userName": uname, "email": email, "password": "EntityQA_Test123!"},
            profiles_collection=self.profiles,
            roles_collection=self.roles,
        )
        self.assertTrue(result["ok"])
        uid = result["data"]["id"]
        self.addCleanup(lambda: delete_user(self.users, uid, profiles_collection=self.profiles))

        now = datetime.now(timezone.utc)
        dup_doc = {
            "userId": ObjectId(uid),
            "preferredLanguage": "en",
            "createdAt": now,
            "updatedAt": now,
        }
        with self.assertRaises(DuplicateKeyError):
            self.profiles.insert_one(dup_doc)


if __name__ == "__main__":
    unittest.main()
