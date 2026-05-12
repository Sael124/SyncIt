import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from bson import ObjectId

from app_core.system_entities import append_audit_log, display_name_from_registration_payload, new_user_profile_document


class FakeAuditCollection:
    def __init__(self):
        self.inserted = []

    def insert_one(self, doc):
        self.inserted.append(dict(doc))
        return SimpleNamespace(inserted_id=doc.get("_id") or ObjectId())


class SystemEntitiesTests(unittest.TestCase):
    def test_display_name_prefers_name_over_full_name(self):
        self.assertEqual(
            display_name_from_registration_payload({"name": "A", "fullName": "B"}),
            "A",
        )

    def test_new_user_profile_includes_display_name_when_present(self):
        oid = ObjectId()
        doc = new_user_profile_document(
            oid,
            {"name": "Test User", "userName": "tuser", "email": "t@example.com", "password": "x"},
        )
        self.assertEqual(doc["userId"], oid)
        self.assertEqual(doc["displayName"], "Test User")
        self.assertEqual(doc["preferredLanguage"], "en")
        self.assertIsInstance(doc["createdAt"], datetime)
        self.assertEqual(doc["createdAt"].tzinfo, timezone.utc)

    def test_append_audit_log_inserts_document(self):
        coll = FakeAuditCollection()
        append_audit_log(
            coll,
            action="user.register",
            resource_type="user",
            resource_id="abc123",
            ip_address="127.0.0.1",
        )
        self.assertEqual(len(coll.inserted), 1)
        row = coll.inserted[0]
        self.assertEqual(row["action"], "user.register")
        self.assertEqual(row["resourceType"], "user")
        self.assertEqual(row["resourceId"], "abc123")
        self.assertEqual(row["ipAddress"], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
