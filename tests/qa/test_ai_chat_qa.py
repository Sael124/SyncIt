"""
QA — AI chat assistant: API responses, topic matching, widget presence.
"""

from __future__ import annotations

import unittest

from app import create_app
from app_core.learning.ai_chat_service import get_chat_response
from app_core.user_service import hash_password
from tests.fake_collection import FakeUsersCollection


class AiChatApiQaTests(unittest.TestCase):
    """Verify the /api/student/ai-chat endpoint."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def _login_student(self):
        self.users.insert_one(
            {
                "userName": "chatstu",
                "email": "chatstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "chatstu@example.com", "password": "StrongPass123"},
        )

    def test_requires_auth(self):
        resp = self.client.post(
            "/api/student/ai-chat", json={"message": "hello"}
        )
        self.assertIn(resp.status_code, (302, 401, 403))

    def test_empty_message_returns_400(self):
        self._login_student()
        resp = self.client.post("/api/student/ai-chat", json={"message": ""})
        self.assertEqual(resp.status_code, 400)

    def test_valid_message_returns_reply(self):
        self._login_student()
        resp = self.client.post(
            "/api/student/ai-chat", json={"message": "What is CI/CD?"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("reply", data)
        self.assertIn("source", data)
        self.assertTrue(len(data["reply"]) > 20)

    def test_cicd_topic_matched(self):
        self._login_student()
        resp = self.client.post(
            "/api/student/ai-chat",
            json={"message": "explain continuous integration"},
        )
        data = resp.get_json()
        self.assertIn("Continuous Integration", data["reply"])

    def test_git_topic_matched(self):
        self._login_student()
        resp = self.client.post(
            "/api/student/ai-chat", json={"message": "how does git branching work?"}
        )
        data = resp.get_json()
        self.assertIn("branch", data["reply"].lower())

    def test_fallback_for_unknown_topic(self):
        self._login_student()
        resp = self.client.post(
            "/api/student/ai-chat",
            json={"message": "xyzzy quantum entanglement"},
        )
        data = resp.get_json()
        self.assertIn("reply", data)
        self.assertIn("not sure", data["reply"].lower())


class AiChatWidgetQaTests(unittest.TestCase):
    """Verify the chat widget HTML appears on student pages."""

    def setUp(self):
        self.users = FakeUsersCollection()
        self.app = create_app(users_collection=self.users)
        self.client = self.app.test_client()

    def _seed_student(self):
        self.users.insert_one(
            {
                "userName": "widgetstu",
                "email": "widgetstu@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "widgetstu@example.com", "password": "StrongPass123"},
        )

    def test_chat_widget_on_dashboard(self):
        self._seed_student()
        html = self.client.get("/dashboard/student").get_data(as_text=True)
        self.assertIn("syncit-chat-widget", html)
        self.assertIn("syncit-chat-fab", html)
        self.assertIn("syncit-chat-panel", html)
        self.assertIn("SyncIt AI", html)

    def test_chat_widget_on_modules_page(self):
        self._seed_student()
        html = self.client.get("/learning-modules").get_data(as_text=True)
        self.assertIn("syncit-chat-widget", html)

    def test_chat_widget_not_on_admin(self):
        self.users.insert_one(
            {
                "userName": "admchat",
                "email": "admchat@example.com",
                "passwordHash": hash_password("AdminPass999!"),
                "role": "admin",
            }
        )
        self.client.post(
            "/api/session/login",
            json={"email": "admchat@example.com", "password": "AdminPass999!"},
        )
        html = self.client.get("/dashboard/admin").get_data(as_text=True)
        self.assertNotIn("syncit-chat-widget", html)


class AiChatServiceQaTests(unittest.TestCase):
    """Unit-level tests for the chat service."""

    def test_empty_message(self):
        result = get_chat_response("")
        self.assertIn("reply", result)
        self.assertEqual(result["source"], "rule-based")

    def test_hello_greeting(self):
        result = get_chat_response("hello")
        self.assertIn("help", result["reply"].lower())

    def test_cicd_match(self):
        result = get_chat_response("What is CI/CD?")
        self.assertIn("Continuous Integration", result["reply"])

    def test_pipeline_match(self):
        result = get_chat_response("What are the pipeline stages?")
        self.assertIn("Checkout", result["reply"])

    def test_git_match(self):
        result = get_chat_response("How do branches work in git?")
        self.assertIn("Branch", result["reply"])

    def test_docker_question_uses_fallback(self):
        result = get_chat_response("what is docker?")
        self.assertIn("not sure", result["reply"].lower())

    def test_testing_match(self):
        result = get_chat_response("tell me about unit testing")
        self.assertIn("Unit Test", result["reply"])

    def test_deployment_match(self):
        result = get_chat_response("how does deployment work?")
        self.assertIn("Staging", result["reply"])

    def test_github_actions_match(self):
        result = get_chat_response("how do GitHub Actions work?")
        self.assertIn("Workflow", result["reply"])

    def test_devops_match(self):
        result = get_chat_response("what is devops culture?")
        self.assertIn("DevOps", result["reply"])

    def test_simulation_match(self):
        result = get_chat_response("how do I use the pipeline simulation?")
        self.assertIn("Run Pipeline", result["reply"])

    def test_fallback(self):
        result = get_chat_response("recipe for banana pancakes")
        self.assertIn("not sure", result["reply"].lower())

    def test_response_has_source(self):
        result = get_chat_response("hello")
        self.assertEqual(result["source"], "rule-based")


if __name__ == "__main__":
    unittest.main()
