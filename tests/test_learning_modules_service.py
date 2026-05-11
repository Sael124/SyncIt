import unittest
from datetime import datetime, timezone

from app_core.learning.modules_service import (
    _normalize_sections,
    list_published_modules,
    update_module_content,
)


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, fields):
        def _field_value(doc, key):
            value = doc.get(key)
            if value is None:
                return ""
            return value

        for key, direction in reversed(fields):
            reverse = direction < 0
            self._docs.sort(key=lambda doc: _field_value(doc, key), reverse=reverse)
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeModulesCollection:
    def __init__(self, docs):
        self.docs = [dict(row) for row in docs]
        self.replaced = []

    def find(self, query, projection=None):
        filtered = []
        for doc in self.docs:
            ok = True
            if query.get("isPublished") is True and not doc.get("isPublished"):
                ok = False
            status_query = (query.get("status") or {}).get("$ne")
            if status_query is not None and doc.get("status") == status_query:
                ok = False
            if ok:
                filtered.append(dict(doc))
        return FakeCursor(filtered)

    def find_one(self, query, projection=None):
        module_id = query.get("moduleId")
        for doc in self.docs:
            if doc.get("moduleId") == module_id:
                return dict(doc)
        return None

    def replace_one(self, query, next_doc):
        self.replaced.append((dict(query), dict(next_doc)))


class LearningModulesServiceTests(unittest.TestCase):
    def test_normalize_sections_rejects_duplicate_ids(self):
        sections = [
            {"sectionId": "a", "title": "T1", "content": "C1", "order": 0},
            {"sectionId": "a", "title": "T2", "content": "C2", "order": 1},
        ]
        self.assertIsNone(_normalize_sections(sections))

    def test_normalize_sections_accepts_and_sorts_valid_rows(self):
        sections = [
            {"sectionId": "b", "title": "B", "content": "2", "order": 2},
            {"id": "a", "title": "A", "content": "1", "order": 1},
        ]
        got = _normalize_sections(sections)
        self.assertIsNotNone(got)
        self.assertEqual([row["sectionId"] for row in got], ["a", "b"])

    def test_list_published_modules_filters_unpublished_and_archived(self):
        coll = FakeModulesCollection(
            [
                {"moduleId": "m2", "title": "Second", "description": "D2", "status": "active", "isPublished": True, "order": 2},
                {"moduleId": "m1", "title": "First", "description": "D1", "status": "archived", "isPublished": True, "order": 1},
                {"moduleId": "m0", "title": "Draft", "description": "D0", "status": "draft", "isPublished": False, "order": 0},
            ]
        )

        got = list_published_modules(coll)

        self.assertEqual(got, [{"id": "m2", "title": "Second", "description": "D2", "status": "active"}])

    def test_update_module_content_rejects_invalid_sections(self):
        coll = FakeModulesCollection([{"_id": "1", "moduleId": "devops-intro", "title": "Old"}])

        result = update_module_content(
            coll,
            "devops-intro",
            {"sections": [{"sectionId": "", "title": "bad", "content": "bad", "order": 0}]},
            actor_email="lecturer@example.com",
        )

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)
        self.assertEqual(coll.replaced, [])

    def test_update_module_content_applies_audit_fields_and_sorts_sections(self):
        coll = FakeModulesCollection(
            [
                {
                    "_id": "1",
                    "moduleId": "devops-intro",
                    "title": "Old title",
                    "description": "Old",
                    "status": "draft",
                    "isPublished": False,
                    "sections": [],
                }
            ]
        )
        payload = {
            "title": " New title ",
            "sections": [
                {"sectionId": "b", "title": "B", "content": "Second", "order": 2},
                {"id": "a", "title": "A", "content": "First", "order": 1},
            ],
            "isPublished": True,
            "status": "active",
        }

        result = update_module_content(coll, "devops-intro", payload, actor_email=" teacher@example.com ")

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 200)
        self.assertEqual(len(coll.replaced), 1)
        _, replaced_doc = coll.replaced[0]
        self.assertEqual(replaced_doc["title"], "New title")
        self.assertEqual(replaced_doc["status"], "active")
        self.assertTrue(replaced_doc["isPublished"])
        self.assertEqual([s["sectionId"] for s in replaced_doc["sections"]], ["a", "b"])
        self.assertEqual(replaced_doc["updatedBy"], "teacher@example.com")
        self.assertIsInstance(replaced_doc["updatedAt"], datetime)
        self.assertEqual(replaced_doc["updatedAt"].tzinfo, timezone.utc)
        self.assertEqual(replaced_doc["sections"][0]["updatedBy"], "teacher@example.com")
        self.assertIsInstance(replaced_doc["sections"][0]["updatedAt"], datetime)


if __name__ == "__main__":
    unittest.main()
