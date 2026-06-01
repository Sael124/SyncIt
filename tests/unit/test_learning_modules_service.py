import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from app_core.learning.modules_service import (
    _normalize_sections,
    create_module_content,
    delete_module_content,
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
            status_query = query.get("status")
            if isinstance(status_query, dict):
                if "$ne" in status_query and doc.get("status") == status_query["$ne"]:
                    ok = False
                if "$in" in status_query and doc.get("status") not in (status_query.get("$in") or []):
                    ok = False
            elif status_query is not None and doc.get("status") != status_query:
                ok = False
            if ok:
                filtered.append(dict(doc))
        return FakeCursor(filtered)

    def find_one(self, query, projection=None):
        for doc in self.docs:
            matched = True
            for key, value in query.items():
                if key == "moduleId":
                    if doc.get("moduleId") != value:
                        matched = False
                    continue
                if key == "status":
                    if isinstance(value, dict) and "$in" in value:
                        if doc.get("status") not in (value.get("$in") or []):
                            matched = False
                    elif doc.get("status") != value:
                        matched = False
                    continue
                if doc.get(key) != value:
                    matched = False
            if matched:
                return dict(doc)
        return None

    def replace_one(self, query, next_doc):
        self.replaced.append((dict(query), dict(next_doc)))

    def insert_one(self, doc):
        row = dict(doc)
        row.setdefault("_id", str(len(self.docs) + 1))
        self.docs.append(row)
        return SimpleNamespace(inserted_id=row["_id"])

    def delete_one(self, query):
        for idx, doc in enumerate(self.docs):
            matched = True
            for key, value in query.items():
                if doc.get(key) != value:
                    matched = False
                    break
            if matched:
                self.docs.pop(idx)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class FakeDeleteManyCollection:
    def __init__(self):
        self.deleted = []

    def delete_many(self, query):
        self.deleted.append(dict(query))
        return SimpleNamespace(deleted_count=1)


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
                {"moduleId": "m3", "title": "Legacy active", "description": "D3", "status": "active", "isPublished": False, "order": 3},
            ]
        )

        got = list_published_modules(coll)

        self.assertEqual(
            got,
            [
                {"id": "m2", "title": "Second", "description": "D2", "status": "active"},
                {"id": "m3", "title": "Legacy active", "description": "D3", "status": "active"},
            ],
        )

    def test_list_available_courses_includes_active_modules_without_publish_flag(self):
        from app_core.learning.modules_service import list_available_courses

        coll = FakeModulesCollection(
            [
                {"moduleId": "live", "title": "Live", "description": "D", "status": "active", "order": 0},
                {"moduleId": "draft", "title": "Draft", "description": "D", "status": "draft", "order": 1},
            ]
        )

        got = list_available_courses(coll)

        self.assertEqual([row["id"] for row in got], ["live"])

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

    def test_create_module_content_inserts_published_active_course(self):
        coll = FakeModulesCollection([])

        result = create_module_content(
            coll,
            {
                "moduleId": "cloud-security-basics",
                "title": "Cloud Security Basics",
                "description": "Learn cloud security fundamentals.",
                "status": "active",
                "isPublished": True,
                "sections": [
                    {"sectionId": "intro", "title": "Intro", "content": "Welcome.", "order": 0},
                ],
            },
            actor_email="admin@example.com",
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 201)
        self.assertEqual(result["data"]["id"], "cloud-security-basics")
        self.assertTrue(result["data"]["isPublished"])
        self.assertEqual(len(coll.docs), 1)
        self.assertEqual(coll.docs[0]["createdBy"], "admin@example.com")

    def test_create_module_content_rejects_duplicate_module_id(self):
        coll = FakeModulesCollection([{"moduleId": "existing-course", "title": "Existing"}])

        result = create_module_content(
            coll,
            {
                "moduleId": "existing-course",
                "title": "Duplicate",
                "description": "Duplicate course.",
                "sections": [
                    {"sectionId": "intro", "title": "Intro", "content": "Welcome.", "order": 0},
                ],
            },
            actor_email="admin@example.com",
        )

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 409)

    def test_delete_module_content_removes_module_and_related_rows(self):
        coll = FakeModulesCollection([{"_id": "1", "moduleId": "temp-course", "title": "Temp"}])
        questions = FakeDeleteManyCollection()
        progress = FakeDeleteManyCollection()
        quizzes = FakeDeleteManyCollection()

        result = delete_module_content(
            coll,
            "temp-course",
            questions_collection=questions,
            progress_collection=progress,
            quizzes_collection=quizzes,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["data"]["id"], "temp-course")
        self.assertEqual(coll.docs, [])
        self.assertEqual(questions.deleted, [{"moduleId": "temp-course"}])
        self.assertEqual(progress.deleted, [{"moduleId": "temp-course"}])
        self.assertEqual(quizzes.deleted, [{"moduleId": "temp-course"}])

    def test_delete_module_content_returns_404_when_missing(self):
        coll = FakeModulesCollection([])

        result = delete_module_content(coll, "missing-course")

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 404)


if __name__ == "__main__":
    unittest.main()
