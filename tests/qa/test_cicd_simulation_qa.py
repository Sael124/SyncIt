"""
QA — CI/CD pipeline simulation: phases, content APIs, SSE streaming, feedback.
"""

from __future__ import annotations

import json
import unittest

from app import create_app
from app_core.learning.cicd_simulation_defaults import PIPELINE_STAGE_ORDER
from app_core.learning.cicd_simulation_service import (
    ALL_PASS_FEEDBACK,
    PIPELINE_STAGES,
    STAGE_FEEDBACK,
    get_simulation_summary,
    run_pipeline_simulation,
)
from app_core.user_service import hash_password
from tests.fake_collection import FakeLearningModulesCollection, FakeUsersCollection


class CicdSimulationPageQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.cicd = FakeLearningModulesCollection([])
        self.app = create_app(
            users_collection=self.users,
            cicd_simulation_collection=self.cicd,
        )
        self.client = self.app.test_client()

    def _seed_student(self):
        self.users.insert_one(
            {
                "userName": "simstu",
                "email": "simstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "simstu@example.com", "password": "StrongPass123"},
        )

    def test_unauthenticated_redirect(self):
        resp = self.client.get("/cicd-simulation")
        self.assertIn(resp.status_code, (302, 303))

    def test_page_loads_for_student(self):
        self._seed_student()
        resp = self.client.get("/cicd-simulation")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("Pipeline Simulation", html)
        self.assertIn("sim-phase-nav", html)
        self.assertIn("sim-learn-overview", html)
        self.assertIn("sim-order-board", html)
        self.assertIn("sim-quiz-view-last", html)
        self.assertIn("sim-stepper", html)
        self.assertIn("sim-run-btn", html)

    def test_page_has_phase_tabs(self):
        self._seed_student()
        html = self.client.get("/cicd-simulation").get_data(as_text=True)
        self.assertIn("sim-phase-tab-learn", html)
        self.assertIn("sim-phase-tab-quiz", html)
        self.assertIn("sim-phase-tab-order", html)
        self.assertIn("sim-phase-tab-run", html)

    def test_content_api_returns_learn_and_quiz(self):
        self._seed_student()
        resp = self.client.get("/api/student/cicd-simulation/content")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("content", data)
        self.assertEqual(len(data["content"].get("learnCards") or []), 5)
        self.assertEqual(len(data["content"].get("quizQuestions") or []), 8)
        self.assertEqual(len(data.get("pipelineStages") or []), 5)

    def test_summary_has_five_stages(self):
        self._seed_student()
        resp = self.client.get("/api/student/cicd-simulation/summary")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["totalStages"], 5)
        names = {s.get("name") for s in data.get("stages") or []}
        self.assertIn("Setup", names)
        self.assertIn("Deploy", names)


class CicdSimulationFlowApiQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.cicd = FakeLearningModulesCollection([])
        self.app = create_app(
            users_collection=self.users,
            cicd_simulation_collection=self.cicd,
        )
        self.client = self.app.test_client()
        self.users.insert_one(
            {
                "userName": "flowstu",
                "email": "flowstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "flowstu@example.com", "password": "StrongPass123"},
        )

    def _complete_learn(self):
        self.client.patch(
            "/api/student/cicd-simulation/progress",
            json={"learnComplete": True},
        )

    def _quiz_answers_passing(self):
        content = self.client.get("/api/student/cicd-simulation/content").get_json()
        answers = {}
        for question in content["content"]["quizQuestions"]:
            answers[question["id"]] = question["correctOptionId"]
        return answers

    def test_run_blocked_before_order(self):
        self._complete_learn()
        quiz = self.client.post(
            "/api/student/cicd-simulation/quiz-submit",
            json={"answers": self._quiz_answers_passing()},
        )
        self.assertTrue(quiz.get_json().get("passed"))
        resp = self.client.get("/api/student/cicd-simulation/run?speed=0.05")
        self.assertEqual(resp.status_code, 403)

    def test_order_unlocks_run(self):
        self._complete_learn()
        self.client.post(
            "/api/student/cicd-simulation/quiz-submit",
            json={"answers": self._quiz_answers_passing()},
        )
        order = self.client.post(
            "/api/student/cicd-simulation/order-check",
            json={"order": list(PIPELINE_STAGE_ORDER)},
        )
        self.assertTrue(order.get_json().get("correct"))
        resp = self.client.get("/api/student/cicd-simulation/run?speed=0.05")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.content_type)

    def test_quiz_submit_persists_last_attempt(self):
        self._complete_learn()
        answers = self._quiz_answers_passing()
        quiz = self.client.post(
            "/api/student/cicd-simulation/quiz-submit",
            json={"answers": answers},
        )
        body = quiz.get_json()
        self.assertTrue(body.get("passed"))
        self.assertIn("lastAttempt", body)
        self.assertEqual(len(body["lastAttempt"].get("results") or []), 8)
        progress = self.client.get("/api/student/cicd-simulation/progress").get_json()
        self.assertTrue(progress.get("quizComplete"))
        self.assertEqual(len(progress.get("quizLastAttempt", {}).get("results") or []), 8)


class CicdSimulationAdminPageQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.cicd = FakeLearningModulesCollection([])
        self.app = create_app(
            users_collection=self.users,
            cicd_simulation_collection=self.cicd,
        )
        self.client = self.app.test_client()

    def _seed_admin(self):
        self.users.insert_one(
            {
                "userName": "simadm",
                "email": "simadm@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "simadm@example.com", "password": "AdminPass999!"},
        )

    def test_admin_content_page_loads(self):
        self._seed_admin()
        resp = self.client.get("/admin/cicd-simulation/content")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("CI/CD Simulation Content", html)
        self.assertIn("Edit content", html)
        self.assertIn("Student preview", html)
        self.assertIn("cicd-content-form", html)

    def test_admin_preview_page_has_workspace_tabs(self):
        self._seed_admin()
        resp = self.client.get("/admin/cicd-simulation")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("Student preview", html)
        self.assertIn('href="/admin/cicd-simulation/content"', html)
        self.assertIn("syncit-admin-body", html)
        self.assertNotIn("cicd-content-form", html)

    def test_admin_can_get_and_put_content(self):
        self._seed_admin()
        get_resp = self.client.get("/api/admin/cicd-simulation/content")
        self.assertEqual(get_resp.status_code, 200)
        payload = get_resp.get_json()
        payload["settings"]["runIntro"] = "Custom intro for tests."
        put_resp = self.client.put(
            "/api/admin/cicd-simulation/content",
            json=payload,
        )
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual(
            put_resp.get_json()["settings"]["runIntro"],
            "Custom intro for tests.",
        )


class CicdSimulationApiQaTests(unittest.TestCase):
    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def _login_student(self):
        self.users.insert_one(
            {
                "userName": "apist",
                "email": "apist@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "apist@example.com", "password": "StrongPass123"},
        )

    def test_summary_requires_auth(self):
        resp = self.client.get("/api/student/cicd-simulation/summary")
        self.assertIn(resp.status_code, (302, 401, 403))

    def test_run_streams_five_stages_on_success(self):
        self._login_student()
        with self.client.session_transaction() as sess:
            sess["cicd_simulation_progress"] = {"orderComplete": True, "runUnlocked": True}
        resp = self.client.get("/api/student/cicd-simulation/run?speed=0.05")
        body = resp.get_data(as_text=True)
        self.assertIn('"type": "pipeline_start"', body)
        self.assertIn('"result": "passed"', body)
        for stage in PIPELINE_STAGES:
            self.assertIn(stage["id"], body)

    def test_run_with_failure_injection(self):
        self._login_student()
        with self.client.session_transaction() as sess:
            sess["cicd_simulation_progress"] = {"orderComplete": True, "runUnlocked": True}
        resp = self.client.get(
            "/api/student/cicd-simulation/run?speed=0.05&fail=test"
        )
        body = resp.get_data(as_text=True)
        self.assertIn('"result": "failed"', body)
        self.assertIn("test", body)
        self.assertNotIn('"stageId": "deploy"', body)


class CicdSimulationServiceQaTests(unittest.TestCase):
    def test_pipeline_has_five_stages(self):
        self.assertEqual(len(PIPELINE_STAGES), 5)
        self.assertEqual([s["id"] for s in PIPELINE_STAGES], list(PIPELINE_STAGE_ORDER))

    def test_get_simulation_summary_shape(self):
        summary = get_simulation_summary()
        self.assertEqual(summary["totalStages"], 5)

    def test_run_pipeline_all_pass(self):
        frames = list(run_pipeline_simulation(speed=0.01))
        last_data = self._extract_last_data(frames)
        self.assertEqual(last_data["type"], "pipeline_end")
        self.assertEqual(last_data["result"], "passed")
        self.assertEqual(last_data["stagesPassed"], 5)

    def test_every_stage_has_feedback(self):
        for stage in PIPELINE_STAGES:
            self.assertIn(stage["id"], STAGE_FEEDBACK)
            fb = STAGE_FEEDBACK[stage["id"]]
            self.assertIn("whatHappened", fb)
            self.assertIn("hints", fb)

    def test_all_pass_feedback_has_required_fields(self):
        self.assertIn("whatHappened", ALL_PASS_FEEDBACK)

    @staticmethod
    def _extract_last_data(frames):
        for frame in reversed(frames):
            for line in frame.strip().split("\n"):
                if line.startswith("data: "):
                    return json.loads(line[len("data: "):])
        return {}


if __name__ == "__main__":
    unittest.main()
