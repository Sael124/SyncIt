"""
QA — CI/CD pipeline simulation: page access, SSE streaming, feedback summary.
"""

from __future__ import annotations

import json
import unittest

from app import create_app
from app_core.learning.cicd_simulation_service import (
    ALL_PASS_FEEDBACK,
    PIPELINE_STAGES,
    STAGE_FEEDBACK,
    get_simulation_summary,
    run_pipeline_simulation,
)
from app_core.user_service import hash_password
from tests.fake_collection import FakeUsersCollection


class CicdSimulationPageQaTests(unittest.TestCase):
    """Verify the /cicd-simulation page renders correctly for students."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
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
        self.assertIn("sim-run-btn", html)
        self.assertIn("sim-pipeline", html)
        self.assertIn("sim-log", html)
        self.assertIn("sim-speed", html)
        self.assertIn("sim-fail", html)

    def test_page_has_controls(self):
        self._seed_student()
        html = self.client.get("/cicd-simulation").get_data(as_text=True)
        self.assertIn("Run Pipeline", html)
        self.assertIn("Speed", html)
        self.assertIn("Inject failure at", html)
        self.assertIn("Live logs", html)
        self.assertIn("Pipeline Summary", html)
        self.assertIn("sim-feedback-section", html)
        self.assertIn("how to investigate", html)

    def test_page_shows_pipeline_flow_section(self):
        self._seed_student()
        html = self.client.get("/cicd-simulation").get_data(as_text=True)
        self.assertIn("Pipeline flow", html)
        self.assertIn("sim-flow-overview", html)
        self.assertIn("sim-pipeline-count", html)
        self.assertIn("How to read the pipeline", html)
        self.assertIn("renderPipelineStages", html)
        self.assertIn("renderFlowOverview", html)

    def test_summary_provides_all_stages_for_display(self):
        self._seed_student()
        resp = self.client.get("/api/student/cicd-simulation/summary")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        stages = data.get("stages") or []
        self.assertEqual(len(stages), len(PIPELINE_STAGES))
        names = {s.get("name") for s in stages}
        self.assertIn("Checkout code", names)
        self.assertIn("Deploy to production", names)
        for stage in stages:
            self.assertTrue(stage.get("id"))
            self.assertTrue(stage.get("name"))
            self.assertTrue(stage.get("description"))

    def test_page_includes_nav(self):
        self._seed_student()
        html = self.client.get("/cicd-simulation").get_data(as_text=True)
        self.assertIn("syncit-app-nav", html)

    def test_admin_redirected_from_student_page(self):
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
        resp = self.client.get("/cicd-simulation")
        self.assertIn(resp.status_code, (302, 303))


class CicdSimulationAdminPageQaTests(unittest.TestCase):
    """Verify the admin CI/CD simulation preview page."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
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

    def test_unauthenticated_redirect(self):
        resp = self.client.get("/admin/cicd-simulation")
        self.assertIn(resp.status_code, (302, 303))

    def test_page_loads_for_admin(self):
        self._seed_admin()
        resp = self.client.get("/admin/cicd-simulation")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("Pipeline Simulation", html)
        self.assertIn("sim-run-btn", html)
        self.assertIn("sim-pipeline", html)
        self.assertIn("syncit-admin-body", html)
        self.assertIn("CI/CD Simulation", html)

    def test_student_redirected_to_student_page(self):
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
        resp = self.client.get("/admin/cicd-simulation")
        self.assertIn(resp.status_code, (302, 303))


class CicdSimulationApiQaTests(unittest.TestCase):
    """Verify the SSE streaming API and summary endpoint."""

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

    def _login_admin(self):
        self.users.insert_one(
            {
                "userName": "apiadm",
                "email": "apiadm@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "apiadm@example.com", "password": "AdminPass999!"},
        )

    def test_summary_endpoint_returns_stages(self):
        self._login_student()
        resp = self.client.get("/api/student/cicd-simulation/summary")
        self.assertEqual(resp.status_code, 200)

    def test_summary_endpoint_works_for_admin(self):
        self._login_admin()
        resp = self.client.get("/api/student/cicd-simulation/summary")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("stages", data)
        data = resp.get_json()
        self.assertIn("totalStages", data)
        self.assertIn("stages", data)
        self.assertEqual(data["totalStages"], len(PIPELINE_STAGES))
        for stage in data["stages"]:
            self.assertIn("id", stage)
            self.assertIn("name", stage)
            self.assertIn("description", stage)

    def test_summary_requires_auth(self):
        resp = self.client.get("/api/student/cicd-simulation/summary")
        self.assertIn(resp.status_code, (302, 401, 403))

    def test_run_endpoint_returns_sse(self):
        self._login_student()
        resp = self.client.get("/api/student/cicd-simulation/run?speed=0.05")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.content_type)

    def test_run_endpoint_works_for_admin(self):
        self._login_admin()
        resp = self.client.get("/api/student/cicd-simulation/run?speed=0.05")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.content_type)

    def test_run_requires_auth(self):
        resp = self.client.get("/api/student/cicd-simulation/run")
        self.assertIn(resp.status_code, (302, 401, 403))

    def test_run_streams_all_stages_on_success(self):
        self._login_student()
        resp = self.client.get("/api/student/cicd-simulation/run?speed=0.05")
        body = resp.get_data(as_text=True)
        self.assertIn('"type": "pipeline_start"', body)
        self.assertIn('"type": "pipeline_end"', body)
        self.assertIn('"result": "passed"', body)
        for stage in PIPELINE_STAGES:
            self.assertIn(stage["id"], body)

    def test_run_with_failure_injection(self):
        self._login_student()
        resp = self.client.get(
            "/api/student/cicd-simulation/run?speed=0.05&fail=unit-tests"
        )
        body = resp.get_data(as_text=True)
        self.assertIn('"result": "failed"', body)
        self.assertIn("unit-tests", body)
        self.assertNotIn('"stageId": "deploy-production"', body)


class CicdSimulationServiceQaTests(unittest.TestCase):
    """Unit-level checks on the simulation service functions."""

    def test_pipeline_stages_have_required_fields(self):
        for stage in PIPELINE_STAGES:
            self.assertIn("id", stage)
            self.assertIn("name", stage)
            self.assertIn("description", stage)
            self.assertIn("duration", stage)
            self.assertIn("logs", stage)
            self.assertIsInstance(stage["logs"], list)
            self.assertGreater(len(stage["logs"]), 0)

    def test_get_simulation_summary_shape(self):
        summary = get_simulation_summary()
        self.assertEqual(summary["totalStages"], len(PIPELINE_STAGES))
        self.assertEqual(len(summary["stages"]), len(PIPELINE_STAGES))

    def test_run_pipeline_yields_sse_frames(self):
        frames = list(run_pipeline_simulation(speed=0.01))
        self.assertGreater(len(frames), 0)
        first_data = None
        for frame in frames:
            for line in frame.strip().split("\n"):
                if line.startswith("data: "):
                    first_data = json.loads(line[len("data: "):])
                    break
            if first_data:
                break
        self.assertIsNotNone(first_data)
        self.assertEqual(first_data["type"], "pipeline_start")

    def test_run_pipeline_all_pass(self):
        frames = list(run_pipeline_simulation(speed=0.01))
        last_data = None
        for frame in reversed(frames):
            for line in frame.strip().split("\n"):
                if line.startswith("data: "):
                    last_data = json.loads(line[len("data: "):])
                    break
            if last_data:
                break
        self.assertIsNotNone(last_data)
        self.assertEqual(last_data["type"], "pipeline_end")
        self.assertEqual(last_data["result"], "passed")
        self.assertEqual(last_data["stagesPassed"], len(PIPELINE_STAGES))

    def test_run_pipeline_with_failure(self):
        frames = list(run_pipeline_simulation(fail_stage="lint", speed=0.01))
        last_data = None
        for frame in reversed(frames):
            for line in frame.strip().split("\n"):
                if line.startswith("data: "):
                    last_data = json.loads(line[len("data: "):])
                    break
            if last_data:
                break
        self.assertIsNotNone(last_data)
        self.assertEqual(last_data["type"], "pipeline_end")
        self.assertEqual(last_data["result"], "failed")
        self.assertLess(last_data["stagesPassed"], len(PIPELINE_STAGES))

    def test_all_pass_feedback_included(self):
        frames = list(run_pipeline_simulation(speed=0.01))
        last_data = self._extract_last_data(frames)
        self.assertIn("feedback", last_data)
        fb = last_data["feedback"]
        self.assertIn("whatHappened", fb)
        self.assertIn("hints", fb)
        self.assertIsInstance(fb["hints"], list)
        self.assertGreater(len(fb["hints"]), 0)

    def test_failure_feedback_matches_stage(self):
        frames = list(run_pipeline_simulation(fail_stage="unit-tests", speed=0.01))
        last_data = self._extract_last_data(frames)
        fb = last_data.get("feedback", {})
        self.assertIn("whatHappened", fb)
        self.assertIn("unit test", fb["whatHappened"].lower())
        self.assertIn("hints", fb)
        self.assertGreater(len(fb["hints"]), 0)

    def test_every_stage_has_feedback(self):
        for stage in PIPELINE_STAGES:
            self.assertIn(stage["id"], STAGE_FEEDBACK, f"Missing feedback for {stage['id']}")
            fb = STAGE_FEEDBACK[stage["id"]]
            self.assertIn("whatHappened", fb)
            self.assertIn("whyItMatters", fb)
            self.assertIn("hints", fb)
            self.assertGreater(len(fb["hints"]), 0)

    def test_all_pass_feedback_has_required_fields(self):
        self.assertIn("whatHappened", ALL_PASS_FEEDBACK)
        self.assertIn("whyItMatters", ALL_PASS_FEEDBACK)
        self.assertIn("hints", ALL_PASS_FEEDBACK)

    @staticmethod
    def _extract_last_data(frames):
        for frame in reversed(frames):
            for line in frame.strip().split("\n"):
                if line.startswith("data: "):
                    return json.loads(line[len("data: "):])
        return {}


if __name__ == "__main__":
    unittest.main()
