import logging
import os
import time
from typing import Any, Optional

from pymongo import MongoClient
from pymongo.errors import PyMongoError

DATABASE_NAME = "SincIt"
USERS_COLLECTION = "users"
ROLES_COLLECTION = "roles"
PERMISSIONS_COLLECTION = "permissions"
USER_ROLES_COLLECTION = "user_roles"
ROLE_PERMISSIONS_COLLECTION = "role_permissions"
USER_PROFILES_COLLECTION = "user_profiles"
AUDIT_LOGS_COLLECTION = "audit_logs"
LEARNING_MODULES_COLLECTION = "learning_modules"
LEARNING_QUESTIONS_COLLECTION = "learning_questions"
LEARNING_QUESTION_ATTEMPTS_COLLECTION = "learning_question_attempts"
LEARNING_QUIZ_RESULTS_COLLECTION = "learning_quiz_results"
LEARNING_PROGRESS_COLLECTION = "learning_progress"
LEARNING_HISTORY_COLLECTION = "learning_history"

logger = logging.getLogger(__name__)


class MongoConnectionManager:
    def __init__(
        self,
        mongo_uri: Optional[str] = None,
        db_name: str = DATABASE_NAME,
        max_retries: int = 3,
        retry_delay_seconds: float = 1.0,
    ) -> None:
        self.mongo_uri = mongo_uri or os.getenv("MONGO_URI", "mongodb://localhost:27017")
        self.db_name = db_name
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds
        self._client: Optional[MongoClient] = None

    def connect(self) -> MongoClient:
        if self._client is not None:
            return self._client

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                client = MongoClient(
                    self.mongo_uri,
                    serverSelectionTimeoutMS=2000,
                    connectTimeoutMS=2000,
                )
                client.admin.command("ping")
                self._client = client
                logger.info("MongoDB connection established on attempt %s.", attempt)
                return client
            except PyMongoError as exc:
                last_error = exc
                logger.warning("MongoDB connection attempt %s failed: %s", attempt, exc)
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay_seconds)

        raise ConnectionError(f"Failed to connect to MongoDB after retries: {last_error}")

    def get_users_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][USERS_COLLECTION]

    def get_roles_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][ROLES_COLLECTION]

    def get_user_profiles_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][USER_PROFILES_COLLECTION]

    def get_audit_logs_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][AUDIT_LOGS_COLLECTION]

    def get_permissions_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][PERMISSIONS_COLLECTION]

    def get_user_roles_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][USER_ROLES_COLLECTION]

    def get_role_permissions_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][ROLE_PERMISSIONS_COLLECTION]

    def get_learning_questions_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_QUESTIONS_COLLECTION]

    def get_learning_modules_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_MODULES_COLLECTION]

    def get_learning_question_attempts_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_QUESTION_ATTEMPTS_COLLECTION]

    def get_learning_quiz_results_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_QUIZ_RESULTS_COLLECTION]

    def get_learning_progress_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_PROGRESS_COLLECTION]

    def get_learning_history_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_HISTORY_COLLECTION]

    def check_connection(self) -> bool:
        try:
            self.connect().admin.command("ping")
            return True
        except (PyMongoError, ConnectionError):
            return False

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

