"""SyncIt MongoDB layout — grouped collections for a simpler Atlas view."""

from __future__ import annotations

from typing import Any, Dict

# --- Platform (identity & audit) ---
CORE_USERS_COLLECTION = "core_users"
CORE_PROFILES_COLLECTION = "core_profiles"
CORE_AUDIT_COLLECTION = "core_audit"

# --- Access control (roles carry permission keys) ---
ACCESS_ROLES_COLLECTION = "access_roles"

# --- Learning (courses, activity, quizzes) ---
LMS_MODULES_COLLECTION = "lms_modules"
LMS_QUESTIONS_COLLECTION = "lms_questions"
LMS_PROGRESS_COLLECTION = "lms_progress"
LMS_QUIZZES_COLLECTION = "lms_quizzes"
LMS_HISTORY_COLLECTION = "lms_history"
LMS_CICD_SIMULATION_COLLECTION = "lms_cicd_simulation"

# Backward-compatible aliases used across the codebase/tests.
USERS_COLLECTION = CORE_USERS_COLLECTION
USER_PROFILES_COLLECTION = CORE_PROFILES_COLLECTION
AUDIT_LOGS_COLLECTION = CORE_AUDIT_COLLECTION
ROLES_COLLECTION = ACCESS_ROLES_COLLECTION
LEARNING_MODULES_COLLECTION = LMS_MODULES_COLLECTION
LEARNING_QUESTIONS_COLLECTION = LMS_QUESTIONS_COLLECTION
LEARNING_PROGRESS_COLLECTION = LMS_PROGRESS_COLLECTION
LEARNING_QUIZ_RESULTS_COLLECTION = LMS_QUIZZES_COLLECTION
LEARNING_HISTORY_COLLECTION = LMS_HISTORY_COLLECTION

# Removed standalone collections (data migrated into access_roles / lms_quizzes).
DEPRECATED_COLLECTIONS = (
    "permissions",
    "role_permissions",
    "user_roles",
    "learning_question_attempts",
    # Legacy names before the 2026-05 reorganisation:
    "users",
    "user_profiles",
    "audit_logs",
    "roles",
    "learning_modules",
    "learning_questions",
    "learning_progress",
    "learning_quiz_results",
)

LEGACY_COLLECTION_RENAMES: Dict[str, str] = {
    "users": CORE_USERS_COLLECTION,
    "user_profiles": CORE_PROFILES_COLLECTION,
    "audit_logs": CORE_AUDIT_COLLECTION,
    "roles": ACCESS_ROLES_COLLECTION,
    "learning_modules": LMS_MODULES_COLLECTION,
    "learning_questions": LMS_QUESTIONS_COLLECTION,
    "learning_progress": LMS_PROGRESS_COLLECTION,
    "learning_quiz_results": LMS_QUIZZES_COLLECTION,
}

DB_GROUPS: Dict[str, Dict[str, Any]] = {
    "core": {
        "label": "Platform",
        "description": "Accounts, profiles, and audit trail.",
        "collections": {
            "users": CORE_USERS_COLLECTION,
            "profiles": CORE_PROFILES_COLLECTION,
            "audit": CORE_AUDIT_COLLECTION,
        },
    },
    "access": {
        "label": "Access",
        "description": "Roles and their permission keys.",
        "collections": {
            "roles": ACCESS_ROLES_COLLECTION,
        },
    },
    "lms": {
        "label": "Learning",
        "description": "Courses, questions, progress, and quiz submissions.",
        "collections": {
            "modules": LMS_MODULES_COLLECTION,
            "questions": LMS_QUESTIONS_COLLECTION,
            "progress": LMS_PROGRESS_COLLECTION,
            "quizzes": LMS_QUIZZES_COLLECTION,
            "history": LMS_HISTORY_COLLECTION,
            "cicd_simulation": LMS_CICD_SIMULATION_COLLECTION,
        },
    },
}


def all_active_collections() -> Dict[str, str]:
    """Flat map of logical keys to physical collection names."""
    out: Dict[str, str] = {}
    for group in DB_GROUPS.values():
        out.update(group["collections"])
    return out


def collection_count() -> int:
    return len(all_active_collections())
