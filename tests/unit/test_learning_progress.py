import unittest
from unittest.mock import MagicMock

from bson import ObjectId

from app import create_app
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.progress_service import (
    PROGRESS_STATUS_COMPLETED,
    PROGRESS_STATUS_IN_PROGRESS,
    PROGRESS_STATUS_NOT_STARTED,
    attach_progress_status_to_modules,
    build_resume_snapshot,
    build_student_learning_progress_payload,
    mark_student_section_completed,
    resolve_module_progress_status,
    upsert_student_section_progress,
)
from app_core.user_service import hash_password
from tests.fake_collection import (
    FakeLearningModulesCollection,
    FakeLearningProgressCollection,
    FakeUsersCollection,
)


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

    def test_upsert_tracks_sections_seen_and_completion_percent(self):
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        progress = FakeLearningProgressCollection()
        uid = ObjectId()
        upsert_student_section_progress(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        upsert_student_section_progress(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-pipeline",
        )
        row = progress.docs[0]
        self.assertEqual(row.get("sectionIdsSeen"), ["devops-overview", "devops-pipeline"])
        self.assertEqual(row.get("moduleCompletionPercent"), 0)
        self.assertNotIn("sectionIdsCompleted", row)
        self.assertIn("createdAt", row)

    def test_mark_completed_updates_percent_and_lessons(self):
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        progress = FakeLearningProgressCollection()
        uid = ObjectId()
        upsert_student_section_progress(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        mark_student_section_completed(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        row = progress.docs[0]
        self.assertEqual(row.get("sectionIdsCompleted"), ["devops-overview"])
        self.assertEqual(row.get("moduleCompletionPercent"), 33)

    def test_build_student_learning_progress_payload_aggregates(self):
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        progress = FakeLearningProgressCollection()
        uid = ObjectId()
        upsert_student_section_progress(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        mark_student_section_completed(
            progress,
            modules,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        payload = build_student_learning_progress_payload(progress, modules, user_id=uid)
        self.assertIn("byModule", payload)
        self.assertEqual(payload.get("modulesStarted"), 1)
        self.assertEqual(payload.get("lessonsCompleted"), 1)
        devops = next((x for x in payload["byModule"] if x.get("moduleId") == "devops-intro"), None)
        self.assertIsNotNone(devops)
        self.assertEqual(devops.get("completionPercent"), 33)
        self.assertEqual(devops.get("sectionsSeenCount"), 1)
        self.assertEqual(devops.get("sectionsCompletedCount"), 1)
        n = len(payload["byModule"])
        self.assertGreater(n, 0)
        self.assertEqual(payload.get("overallProgressPercent"), round(33 / n))

    def test_build_resume_snapshot_empty(self):
        progress = MagicMock()
        progress.find_one.return_value = None
        modules = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        snap = build_resume_snapshot(progress, modules, user_id=ObjectId())
        self.assertFalse(snap.get("available"))

    def test_resolve_module_progress_status_rules(self):
        self.assertEqual(
            resolve_module_progress_status(catalog_status="soon"),
            "soon",
        )
        self.assertEqual(
            resolve_module_progress_status(
                section_count=3,
                sections_completed_count=3,
            ),
            PROGRESS_STATUS_COMPLETED,
        )
        self.assertEqual(
            resolve_module_progress_status(sections_seen_count=1),
            PROGRESS_STATUS_IN_PROGRESS,
        )
        self.assertEqual(resolve_module_progress_status(), PROGRESS_STATUS_NOT_STARTED)

    def test_attach_progress_status_to_modules(self):
        modules_coll = FakeLearningModulesCollection(BUILTIN_LEARNING_MODULES)
        progress = FakeLearningProgressCollection()
        uid = ObjectId()
        upsert_student_section_progress(
            progress,
            modules_coll,
            user_id=uid,
            module_id="devops-intro",
            section_id="devops-overview",
        )
        modules = [
            {"id": "devops-intro", "title": "DevOps", "status": "published"},
            {"id": "other-mod", "title": "Other", "status": "published"},
        ]
        attach_progress_status_to_modules(
            modules, progress, modules_coll, user_id=uid
        )
        devops = next(m for m in modules if m["id"] == "devops-intro")
        other = next(m for m in modules if m["id"] == "other-mod")
        self.assertEqual(devops.get("progressStatus"), PROGRESS_STATUS_IN_PROGRESS)
        self.assertEqual(other.get("progressStatus"), PROGRESS_STATUS_NOT_STARTED)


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

    def test_api_student_modules_includes_progress_status(self):
        self.client.post(
            "/api/session/login",
            json={"email": "progressstu@example.com", "password": "StrongPass123"},
        )
        self.client.post(
            "/api/student/learning-progress",
            json={"moduleId": "devops-intro", "sectionId": "devops-overview"},
        )
        resp = self.client.get("/api/student/modules")
        self.assertEqual(resp.status_code, 200)
        modules = (resp.get_json() or {}).get("learningModules") or []
        devops = next((m for m in modules if m.get("id") == "devops-intro"), None)
        self.assertIsNotNone(devops)
        self.assertEqual(devops.get("progressStatus"), PROGRESS_STATUS_IN_PROGRESS)
        self.assertIn("sectionCount", devops)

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

    def test_get_learn_page_records_initial_section_progress(self):
        self.client.post(
            "/api/session/login",
            json={"email": "progressstu@example.com", "password": "StrongPass123"},
        )
        self.assertEqual(len(self.progress.docs), 0)
        page = self.client.get("/learn/devops-intro")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(len(self.progress.docs), 1)
        row = self.progress.docs[0]
        self.assertEqual(row.get("moduleId"), "devops-intro")
        self.assertEqual(row.get("lastSectionId"), "devops-overview")

    def test_get_learning_progress_api_returns_aggregate(self):
        self.client.post(
            "/api/session/login",
            json={"email": "progressstu@example.com", "password": "StrongPass123"},
        )
        self.client.post(
            "/api/student/learning-progress",
            json={
                "moduleId": "devops-intro",
                "sectionId": "devops-overview",
                "sectionCompleted": True,
            },
        )
        r = self.client.get("/api/student/learning-progress")
        self.assertEqual(r.status_code, 200)
        body = r.get_json() or {}
        self.assertIn("byModule", body)
        self.assertEqual(body.get("modulesStarted"), 1)
        self.assertEqual(body.get("lessonsCompleted"), 1)
        devops = next((x for x in body["byModule"] if x.get("moduleId") == "devops-intro"), None)
        self.assertIsNotNone(devops)
        self.assertEqual(devops.get("completionPercent"), 33)
        n = len(body["byModule"])
        self.assertEqual(body.get("overallProgressPercent"), round(33 / n))

    def test_home_progress_persists_and_matches_progress_api(self):
        self.client.post(
            "/api/session/login",
            json={"email": "progressstu@example.com", "password": "StrongPass123"},
        )
        self.client.post(
            "/api/student/learning-progress",
            json={
                "moduleId": "devops-intro",
                "sectionId": "devops-overview",
                "sectionCompleted": True,
            },
        )
        self.client.post(
            "/api/student/learning-progress",
            json={
                "moduleId": "devops-intro",
                "sectionId": "devops-pipeline",
                "sectionCompleted": True,
            },
        )
        home = self.client.get("/api/student/home")
        prog = self.client.get("/api/student/learning-progress")
        self.assertEqual(home.status_code, 200)
        self.assertEqual(prog.status_code, 200)
        hg = home.get_json() or {}
        pg = prog.get_json() or {}
        self.assertEqual(hg.get("progressPercent"), pg.get("overallProgressPercent"))
        n = len(pg.get("byModule") or [])
        self.assertEqual(hg.get("progressPercent"), round(66 / n))
        self.assertEqual((hg.get("stats") or {}).get("lessonsCompleted"), 2)
        mods = hg.get("learningModules") or []
        d = next((x for x in mods if x.get("id") == "devops-intro"), None)
        self.assertIsNotNone(d)
        self.assertEqual(d.get("completionPercent"), 66)


if __name__ == "__main__":
    unittest.main()
