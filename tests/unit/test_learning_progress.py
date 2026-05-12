import unittest
from unittest.mock import MagicMock

from bson import ObjectId

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.progress_service import build_resume_snapshot, upsert_student_section_progress
from app_core.user_service import hash_password
from tests.fake_collection import FakeLearningModulesCollection, FakeUsersCollection


class ProgressServiceTests(unittest.TestCase):
    def test_upsert_rejects_unknown_section(self):
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        progress = MagicMock()
        uid = ObjectId()
        result = upsert_student_section_progress(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="no-such-section",
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)
        progress.update_one.assert_not_called()

    def test_upsert_writes_for_valid_section(self):
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        progress = MagicMock()
        uid = ObjectId()
        result = upsert_student_section_progress(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        self.assertTrue(result["ok"])
        progress.update_one.assert_called_once()
        call_kw = progress.update_one.call_args[1]
        self.assertTrue(call_kw.get("upsert"))

    def test_build_resume_snapshot_empty(self):
        progress = MagicMock()
        progress.find_one.return_value = None
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        snap = build_resume_snapshot(progress, modules, user_id=ObjectId())
        self.assertFalse(snap.get("available"))


class FakeLearningProgressCollection:
    def __init__(self):
        self.docs: list = []

    def find_one(self, query, sort=None):
        uid = query.get("userId")
        rows = [d for d in self.docs if d.get("userId") == uid]
        if not rows:
            return None
        if sort:
            key, direction = sort[0]
            rev = direction < 0

            def sort_key(d):
                v = d.get(key)
                if hasattr(v, "timestamp"):
                    return v.timestamp()
                return 0.0

            rows = sorted(rows, key=sort_key, reverse=rev)
        return dict(rows[0])

    def update_one(self, query, update, upsert=False):
        uid = query.get("userId")
        mid = query.get("moduleId")
        setv = update.get("$set", {})
        ins = update.get("$setOnInsert", {})
        for i, d in enumerate(self.docs):
            if d.get("userId") == uid and d.get("moduleId") == mid:
                d.update(setv)
                return MagicMock(matched_count=1, modified_count=1)
        if upsert:
            row = dict(ins)
            row.update(setv)
            self.docs.append(row)
            return MagicMock(matched_count=0, upserted_id=1)
        return MagicMock(matched_count=0, modified_count=0)


class StudentProgressApiTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.users.insert_one(
            {
                "userName": "progresstu",
                "email": "progressstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        self.progress = FakeLearningProgressCollection()
        self.app = create_app(
            users_collection=self.users,
            learning_modules_collection=self.modules,
            learning_progress_collection=self.progress,
        )
        self.client = self.app.test_client()

    def test_post_progress_then_home_includes_resume(self):
        self.client.post(
            "/api/session/login",
            json={"email": "progressstu@example.com", "password": "StrongPass123"},
        )
        resp = self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-pipeline"},
        )
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))

        home = self.client.get("/api/student/home")
        self.assertEqual(home.status_code, 200)
        body = home.get_json() or {}
        resume = body.get("resume") or {}
        self.assertTrue(resume.get("available"))
        self.assertEqual(resume.get("moduleId"), "devops-intro")
        self.assertIn("devops-pipeline", resume.get("resumeHref", ""))


if __name__ == "__main__":
    unittest.main()
