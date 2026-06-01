import os
import unittest
from unittest.mock import MagicMock, patch

from pymongo.errors import PyMongoError

from app_core.db import (
    resolve_database_name,
    resolve_mongo_uri,
    AUDIT_LOGS_COLLECTION,
    LEARNING_MODULES_COLLECTION,
    LEARNING_QUESTION_ATTEMPTS_COLLECTION,
    LEARNING_QUESTIONS_COLLECTION,
    LEARNING_QUIZ_RESULTS_COLLECTION,
    LEARNING_PROGRESS_COLLECTION,
    LEARNING_HISTORY_COLLECTION,
    PERMISSIONS_COLLECTION,
    ROLE_PERMISSIONS_COLLECTION,
    ROLES_COLLECTION,
    USERS_COLLECTION,
    USER_PROFILES_COLLECTION,
    USER_ROLES_COLLECTION,
    MongoConnectionManager,
)

_TEST_ATLAS_URI = "mongodb+srv://unittest:pass@cluster.example.mongodb.net/?appName=Test"


class MongoConnectionManagerTests(unittest.TestCase):
    def test_resolve_database_name_reads_env_on_each_call(self):
        prev = os.environ.get("DATABASE_NAME")
        try:
            os.environ["DATABASE_NAME"] = "integration_test_db"
            self.assertEqual(resolve_database_name(), "integration_test_db")
            self.assertEqual(resolve_database_name("override_db"), "override_db")
        finally:
            if prev is None:
                os.environ.pop("DATABASE_NAME", None)
            else:
                os.environ["DATABASE_NAME"] = prev

    def test_resolve_mongo_uri_requires_atlas_env(self):
        with patch("app_core.db.MONGO_URI", None):
            with self.assertRaises(ValueError) as ctx:
                resolve_mongo_uri()
        self.assertIn("MONGO_URI is not set", str(ctx.exception))

    def test_resolve_mongo_uri_rejects_non_atlas(self):
        with patch("app_core.db._allow_local_mongo", return_value=False):
            with self.assertRaises(ValueError) as ctx:
                resolve_mongo_uri("mongodb://127.0.0.1:27017")
        self.assertIn("Atlas", str(ctx.exception))

    def test_connect_returns_cached_client_without_new_connection(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI, max_retries=2)
        cached = MagicMock()
        manager._client = cached

        with patch("app_core.db.MongoClient") as mongo_cls:
            got = manager.connect()

        self.assertIs(got, cached)
        mongo_cls.assert_not_called()

    def test_connect_retries_then_succeeds(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI, max_retries=3, retry_delay_seconds=0.01)
        first = PyMongoError("temporary error")
        good_client = MagicMock()
        good_client.admin.command.return_value = {"ok": 1}

        with patch("app_core.db.MongoClient", side_effect=[first, good_client]) as mongo_cls, patch("app_core.db.time.sleep") as sleep:
            got = manager.connect()

        self.assertIs(got, good_client)
        self.assertIs(manager._client, good_client)
        self.assertEqual(mongo_cls.call_count, 2)
        sleep.assert_called_once_with(0.01)

    def test_connect_raises_connection_error_after_all_retries(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI, max_retries=2, retry_delay_seconds=0.01)
        err = PyMongoError("db down")

        with patch("app_core.db.MongoClient", side_effect=err), patch("app_core.db.time.sleep") as sleep:
            with self.assertRaises(ConnectionError) as raised:
                manager.connect()

        self.assertIn("Failed to connect to MongoDB", str(raised.exception))
        self.assertEqual(sleep.call_count, 1)

    def test_collection_getters_use_expected_collection_names(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI, db_name="UnitTestDB")
        fake_client = MagicMock()
        manager.connect = MagicMock(return_value=fake_client)

        self.assertIs(manager.get_users_collection(), fake_client["UnitTestDB"][USERS_COLLECTION])
        self.assertIs(manager.get_roles_collection(), fake_client["UnitTestDB"][ROLES_COLLECTION])
        self.assertIs(manager.get_permissions_collection(), fake_client["UnitTestDB"][PERMISSIONS_COLLECTION])
        self.assertIs(manager.get_user_profiles_collection(), fake_client["UnitTestDB"][USER_PROFILES_COLLECTION])
        self.assertIs(manager.get_audit_logs_collection(), fake_client["UnitTestDB"][AUDIT_LOGS_COLLECTION])
        self.assertIs(manager.get_user_roles_collection(), fake_client["UnitTestDB"][USER_ROLES_COLLECTION])
        self.assertIs(
            manager.get_role_permissions_collection(),
            fake_client["UnitTestDB"][ROLE_PERMISSIONS_COLLECTION],
        )
        self.assertIs(
            manager.get_learning_modules_collection(),
            fake_client["UnitTestDB"][LEARNING_MODULES_COLLECTION],
        )
        self.assertIs(
            manager.get_learning_questions_collection(),
            fake_client["UnitTestDB"][LEARNING_QUESTIONS_COLLECTION],
        )
        self.assertIs(
            manager.get_learning_question_attempts_collection(),
            fake_client["UnitTestDB"][LEARNING_QUESTION_ATTEMPTS_COLLECTION],
        )
        self.assertIs(
            manager.get_learning_quiz_results_collection(),
            fake_client["UnitTestDB"][LEARNING_QUIZ_RESULTS_COLLECTION],
        )
        self.assertIs(
            manager.get_learning_progress_collection(),
            fake_client["UnitTestDB"][LEARNING_PROGRESS_COLLECTION],
        )
        self.assertIs(
            manager.get_learning_history_collection(),
            fake_client["UnitTestDB"][LEARNING_HISTORY_COLLECTION],
        )

    def test_check_connection_false_when_connect_raises_connection_error(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI)
        manager.connect = MagicMock(side_effect=ConnectionError("no db"))
        self.assertFalse(manager.check_connection())

    def test_check_connection_false_when_ping_raises_pymongo_error(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI)
        fake_client = MagicMock()
        fake_client.admin.command.side_effect = PyMongoError("ping failed")
        manager.connect = MagicMock(return_value=fake_client)
        self.assertFalse(manager.check_connection())

    def test_close_closes_client_and_resets_cache(self):
        manager = MongoConnectionManager(mongo_uri=_TEST_ATLAS_URI)
        fake_client = MagicMock()
        manager._client = fake_client

        manager.close()

        fake_client.close.assert_called_once()
        self.assertIsNone(manager._client)


if __name__ == "__main__":
    unittest.main()
