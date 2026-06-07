import logging
import os
import time
from typing import Any, Optional, Tuple
import certifi
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError
from pymongo.server_api import ServerApi

from app_core.db_schema import (
    ACCESS_ROLES_COLLECTION,
    CORE_AUDIT_COLLECTION,
    CORE_PROFILES_COLLECTION,
    CORE_USERS_COLLECTION,
    LMS_MODULES_COLLECTION,
    LMS_PROGRESS_COLLECTION,
    LMS_QUESTIONS_COLLECTION,
    LMS_QUIZZES_COLLECTION,
    LMS_HISTORY_COLLECTION,
    LMS_CICD_SIMULATION_COLLECTION,
    AUDIT_LOGS_COLLECTION,
    LEARNING_MODULES_COLLECTION,
    LEARNING_PROGRESS_COLLECTION,
    LEARNING_QUESTIONS_COLLECTION,
    LEARNING_QUIZ_RESULTS_COLLECTION,
    LEARNING_HISTORY_COLLECTION,
    ROLES_COLLECTION,
    USER_PROFILES_COLLECTION,
    USERS_COLLECTION,
)

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")


def resolve_database_name(db_name: Optional[str] = None) -> str:
    """Database name from explicit arg or ``DATABASE_NAME`` env (read on each call)."""
    if db_name is not None and str(db_name).strip():
        return str(db_name).strip()
    return (os.getenv("DATABASE_NAME") or "syncit_db").strip() or "syncit_db"


DATABASE_NAME = resolve_database_name()

logger = logging.getLogger(__name__)


def _allow_local_mongo() -> bool:
    """GitHub Actions CI uses a local Mongo service; local dev should use Atlas only."""
    return os.getenv("CI", "").strip().lower() in ("1", "true", "yes")


def resolve_mongo_uri(explicit: Optional[str] = None) -> str:
    """Return MongoDB URI from argument or MONGO_URI in .env. Local dev must use Atlas."""
    uri = (explicit or MONGO_URI or "").strip()
    if not uri:
        raise ValueError(
            "MONGO_URI is not set. Add your MongoDB Atlas connection string to .env, e.g. "
            "MONGO_URI=mongodb+srv://<user>:<password>@cluster....mongodb.net/?appName=..."
        )
    if not _allow_local_mongo() and not _is_atlas_uri(uri):
        raise ValueError(
            "MONGO_URI must be a MongoDB Atlas connection string (mongodb+srv://...). "
            "Set it in .env; local mongodb:// URIs are not used for local development."
        )
    return uri


def _is_atlas_uri(uri: str) -> bool:
    return uri.startswith("mongodb+srv://") or ".mongodb.net" in uri


def _mongo_client_kwargs(
    uri: str,
    *,
    server_selection_timeout_ms: int = 2000,
    connect_timeout_ms: int = 2000,
) -> dict:
    """Build PyMongo kwargs; Atlas uses Server API v1, certifi CA bundle, and longer timeouts."""

    if _is_atlas_uri(uri):
        import certifi

        return {
            "server_api": ServerApi("1"),
            "serverSelectionTimeoutMS": max(server_selection_timeout_ms, 15000),
            "connectTimeoutMS": max(connect_timeout_ms, 15000),
            "tls": True,
            "tlsCAFile": certifi.where(),
        }

    return {
        "serverSelectionTimeoutMS": server_selection_timeout_ms,
        "connectTimeoutMS": connect_timeout_ms,
    }


def create_mongo_client(
    mongo_uri: Optional[str] = None,
    *,
    server_selection_timeout_ms: int = 2000,
    connect_timeout_ms: int = 2000,
) -> MongoClient:
    """Create a PyMongo client (Atlas: ServerApi v1 + TLS; local: plain connection)."""
    uri = resolve_mongo_uri(mongo_uri)
    return MongoClient(
        uri,
        **_mongo_client_kwargs(
            uri,
            server_selection_timeout_ms=server_selection_timeout_ms,
            connect_timeout_ms=connect_timeout_ms,
        ),
    )


def ping_mongo(client: MongoClient, *, atlas: bool = False) -> None:
    """Ping the deployment; prints Atlas success message or re-raises on failure."""
    try:
        client.admin.command("ping")
        if atlas:
            print("Pinged your deployment. You successfully connected to MongoDB!")
        else:
            print("MongoDB connected!")
    except Exception as exc:
        print(exc)
        raise


def get_database(
    mongo_uri: Optional[str] = None,
    db_name: Optional[str] = None,
) -> Tuple[MongoClient, Database]:
    """Connect using MONGO_URI from .env and return client + database."""
    uri = resolve_mongo_uri(mongo_uri)
    client = create_mongo_client(uri)
    db = client[resolve_database_name(db_name)]
    ping_mongo(client, atlas=_is_atlas_uri(uri))
    return client, db

class InMemoryDbManager:
    """Placeholder manager when unit tests inject in-memory collections (no Mongo URI)."""

    def check_connection(self) -> bool:
        return False

    def close(self) -> None:
        return None

    def _unavailable(self) -> None:
        raise ConnectionError("database connection unavailable.")

    def get_users_collection(self) -> Any:
        self._unavailable()

    def get_roles_collection(self) -> Any:
        self._unavailable()

    def get_user_profiles_collection(self) -> Any:
        self._unavailable()

    def get_audit_logs_collection(self) -> Any:
        self._unavailable()

    def get_learning_questions_collection(self) -> Any:
        self._unavailable()

    def get_learning_modules_collection(self) -> Any:
        self._unavailable()

    def get_learning_quiz_results_collection(self) -> Any:
        self._unavailable()

    def get_learning_progress_collection(self) -> Any:
        self._unavailable()

class MongoConnectionManager:
    def __init__(
        self,
        mongo_uri: Optional[str] = None,
        db_name: Optional[str] = None,
        max_retries: int = 3,
        retry_delay_seconds: float = 1.0,
    ) -> None:
        self.mongo_uri = resolve_mongo_uri(mongo_uri)
        self._db_name_explicit = db_name
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds
        self._client: Optional[MongoClient] = None

    @property
    def db_name(self) -> str:
        return resolve_database_name(self._db_name_explicit)

    def connect(self) -> MongoClient:
        if self._client is not None:
            return self._client

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                client = create_mongo_client(self.mongo_uri)
                ping_mongo(client, atlas=_is_atlas_uri(self.mongo_uri))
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
        return client[self.db_name][CORE_USERS_COLLECTION]

    def get_roles_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][ACCESS_ROLES_COLLECTION]

    def get_user_profiles_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][CORE_PROFILES_COLLECTION]

    def get_audit_logs_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][CORE_AUDIT_COLLECTION]

    def get_learning_questions_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LMS_QUESTIONS_COLLECTION]

    def get_learning_modules_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LMS_MODULES_COLLECTION]

    def get_learning_quiz_results_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LMS_QUIZZES_COLLECTION]

    def get_learning_progress_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LMS_PROGRESS_COLLECTION]

    def get_learning_history_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LEARNING_HISTORY_COLLECTION]

    def get_cicd_simulation_collection(self) -> Any:
        client = self.connect()
        return client[self.db_name][LMS_CICD_SIMULATION_COLLECTION]

    def check_connection(self) -> bool:
        try:
            client = self.connect()
            client.admin.command("ping")
            return True
        except (PyMongoError, ConnectionError):
            return False

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
