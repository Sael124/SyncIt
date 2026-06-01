import os
from datetime import datetime, timezone

from pymongo import ASCENDING

from app_core.user_service import DEFAULT_REGISTRATION_ROLE, hash_password, normalize_role

from app_core.learning.questions_defaults import (
    BUILTIN_QUESTIONS_BY_MODULE,
    seed_all_builtin_learning_questions,
)

from app_core.db import (
    AUDIT_LOGS_COLLECTION,
    DATABASE_NAME,
    get_database,
    LEARNING_MODULES_COLLECTION,
    LEARNING_QUESTION_ATTEMPTS_COLLECTION,
    LEARNING_QUESTIONS_COLLECTION,
    LEARNING_QUIZ_RESULTS_COLLECTION,
    LEARNING_PROGRESS_COLLECTION,
    LEARNING_HISTORY_COLLECTION,
    PERMISSIONS_COLLECTION,
    ROLE_PERMISSIONS_COLLECTION,
    ROLES_COLLECTION,
    USER_PROFILES_COLLECTION,
    USER_ROLES_COLLECTION,
    USERS_COLLECTION,
)
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.history_schema import learning_history_validator

DEFAULT_ADMIN_EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@sincit.local")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "ChangeMe123!")

BUILTIN_ROLES = [
    {
        "roleKey": "admin",
        "name": "Administrator",
        "description": "System administrators with full user-management access.",
        "isSystem": True,
    },
    {
        "roleKey": "student",
        "name": "Student",
        "description": "Regular learner access to student dashboard and modules.",
        "isSystem": True,
    },
]

BUILTIN_PERMISSIONS = [
    {
        "permissionKey": "dashboard.view_student",
        "resource": "dashboard",
        "action": "view_student",
        "description": "View the student dashboard.",
    },
    {
        "permissionKey": "dashboard.view_admin",
        "resource": "dashboard",
        "action": "view_admin",
        "description": "View the admin dashboard.",
    },
    {
        "permissionKey": "users.read",
        "resource": "users",
        "action": "read",
        "description": "View user records.",
    },
    {
        "permissionKey": "users.write",
        "resource": "users",
        "action": "write",
        "description": "Create, update, and delete user records.",
    },
    {
        "permissionKey": "modules.view",
        "resource": "modules",
        "action": "view",
        "description": "View learning modules.",
    },
    {
        "permissionKey": "modules.navigate",
        "resource": "modules",
        "action": "navigate",
        "description": "Navigate sections inside a learning module.",
    },
]

BUILTIN_ROLE_PERMISSIONS = {
    "student": ["dashboard.view_student", "modules.view", "modules.navigate"],
    "admin": [
        "dashboard.view_admin",
        "dashboard.view_student",
        "users.read",
        "users.write",
        "modules.view",
        "modules.navigate",
    ],
}
_BUILTIN_ROLE_KEYS = [role["roleKey"] for role in BUILTIN_ROLES]
_BUILTIN_PERMISSION_KEYS = [perm["permissionKey"] for perm in BUILTIN_PERMISSIONS]


def _utcnow():
    return datetime.now(timezone.utc)


def _ensure_roles_catalog(db) -> None:
    """Seed canonical roles; ``users.role`` matches ``roles.slug``."""
    roles_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["slug", "label", "description", "isSystem", "sortOrder", "createdAt"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "slug": {"bsonType": "string", "minLength": 1, "maxLength": 64},
                "label": {"bsonType": "string", "minLength": 1},
                "description": {"bsonType": "string", "minLength": 1},
                "isSystem": {"bsonType": "bool"},
                "sortOrder": {"bsonType": "int"},
                "createdAt": {"bsonType": "date"},
            },
        }
    }

    if ROLES_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": ROLES_COLLECTION,
                "validator": roles_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(ROLES_COLLECTION, validator=roles_validator)

    rcoll = db[ROLES_COLLECTION]

    # Drop obsolete legacy index from older RBAC schema revisions.
    # Current canonical key is roles.slug; roleKey index can block migrations.
    try:
        rcoll.drop_index("roleKey_1")
    except Exception:
        pass

    # Normalize legacy role rows before creating/ensuring unique index on slug.
    # Older snapshots may have roleKey/name fields or null slug values.
    legacy_rows = list(
        rcoll.find(
            {
                "$or": [
                    {"slug": {"$exists": False}},
                    {"slug": None},
                    {"slug": ""},
                ]
            }
        )
    )
    for row in legacy_rows:
        normalized_slug = normalize_role((row.get("slug") or row.get("roleKey") or "").strip(), fallback="")
        normalized_label = (row.get("label") or row.get("name") or normalized_slug.title() or "Role").strip()
        if normalized_slug:
            rcoll.update_one(
                {"_id": row["_id"]},
                {
                    "$set": {
                        "slug": normalized_slug,
                        "label": normalized_label,
                        "description": (row.get("description") or f"{normalized_label} role").strip(),
                        "isSystem": bool(row.get("isSystem", True)),
                        "sortOrder": int(row.get("sortOrder", 99)),
                        "createdAt": row.get("createdAt") or _utcnow(),
                        "roleKey": normalized_slug,
                    },
                    "$unset": {"name": ""},
                },
            )
        else:
            # Unrecoverable role row; remove to allow strict validator + unique index.
            rcoll.delete_one({"_id": row["_id"]})

    # Ensure only one row per slug before creating unique index.
    for canonical in ("admin", "student"):
        dupes = list(rcoll.find({"slug": canonical}).sort([("createdAt", ASCENDING), ("_id", ASCENDING)]))
        for extra in dupes[1:]:
            rcoll.delete_one({"_id": extra["_id"]})

    rcoll.create_index([("slug", ASCENDING)], unique=True)

    now = _utcnow()
    seed = [
        {
            "slug": "admin",
            "label": "Administrator",
            "description": "Staff: manage users, modules, and platform content.",
            "isSystem": True,
            "sortOrder": 1,
            "createdAt": now,
        },
        {
            "slug": "student",
            "label": "Student",
            "description": "Learner: access published modules and quizzes.",
            "isSystem": True,
            "sortOrder": 2,
            "createdAt": now,
        },
    ]
    for row in seed:
        if rcoll.count_documents({"slug": row["slug"]}) == 0:
            rcoll.insert_one(dict(row))
            print(f"[OK] Seeded role '{row['slug']}'.")


def _ensure_user_profiles_collection(db) -> None:
    profiles_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["userId", "preferredLanguage", "createdAt", "updatedAt"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userId": {"bsonType": "objectId"},
                "displayName": {"bsonType": "string", "maxLength": 200},
                "photoUrl": {"bsonType": "string", "maxLength": 2048},
                "preferredLanguage": {"bsonType": "string", "minLength": 2, "maxLength": 32},
                "createdAt": {"bsonType": "date"},
                "updatedAt": {"bsonType": "date"},
            },
        }
    }

    if USER_PROFILES_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": USER_PROFILES_COLLECTION,
                "validator": profiles_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(USER_PROFILES_COLLECTION, validator=profiles_validator)

    db[USER_PROFILES_COLLECTION].create_index([("userId", ASCENDING)], unique=True)


def _ensure_learning_history_collection(db) -> None:
    """Append-only learner activity log (module opens, sections, quizzes, progress)."""
    history_validator = learning_history_validator()

    if LEARNING_HISTORY_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_HISTORY_COLLECTION,
                "validator": history_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_HISTORY_COLLECTION, validator=history_validator)

    hcoll = db[LEARNING_HISTORY_COLLECTION]
    hcoll.create_index([("userId", ASCENDING), ("occurredAt", ASCENDING)])
    hcoll.create_index([("userEmail", ASCENDING), ("occurredAt", ASCENDING)])
    hcoll.create_index([("userId", ASCENDING), ("moduleId", ASCENDING), ("occurredAt", ASCENDING)])
    hcoll.create_index([("eventType", ASCENDING), ("occurredAt", ASCENDING)])


def _ensure_audit_logs_collection(db) -> None:
    audit_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["action", "resourceType", "createdAt"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "action": {"bsonType": "string", "minLength": 1, "maxLength": 128},
                "resourceType": {"bsonType": "string", "minLength": 1, "maxLength": 64},
                "resourceId": {"bsonType": "string", "maxLength": 64},
                "actorUserId": {"bsonType": "objectId"},
                "actorEmail": {"bsonType": "string", "maxLength": 254},
                "details": {"bsonType": "object"},
                "ipAddress": {"bsonType": "string", "maxLength": 45},
                "createdAt": {"bsonType": "date"},
            },
        }
    }

    if AUDIT_LOGS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": AUDIT_LOGS_COLLECTION,
                "validator": audit_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(AUDIT_LOGS_COLLECTION, validator=audit_validator)

    acoll = db[AUDIT_LOGS_COLLECTION]
    acoll.create_index([("createdAt", ASCENDING)])
    acoll.create_index([("action", ASCENDING), ("createdAt", ASCENDING)])
    acoll.create_index([("resourceType", ASCENDING), ("resourceId", ASCENDING), ("createdAt", ASCENDING)])
    acoll.create_index([("actorUserId", ASCENDING), ("createdAt", ASCENDING)])


def _backfill_user_profiles(db) -> None:
    """One profile row per existing user (idempotent)."""
    users = db[USERS_COLLECTION]
    profiles = db[USER_PROFILES_COLLECTION]
    now = _utcnow()
    added = 0
    for doc in users.find({}, {"_id": 1}):
        uid = doc.get("_id")
        if uid is None:
            continue
        if profiles.count_documents({"userId": uid}) > 0:
            continue
        profiles.insert_one(
            {
                "userId": uid,
                "preferredLanguage": "en",
                "createdAt": now,
                "updatedAt": now,
            }
        )
        added += 1
    if added:
        print(f"[OK] Backfilled {added} user_profiles row(s).")


def _ensure_initial_admin(db) -> None:
    """Create the first admin user only if no admin exists."""
    users = db[USERS_COLLECTION]
    existing_admin = users.find_one({"role": "admin"})
    if existing_admin:
        print("[OK] Initial admin already exists.")
        return

    users.insert_one(
        {
            "userName": "admin",
            "email": DEFAULT_ADMIN_EMAIL,
            "passwordHash": hash_password(DEFAULT_ADMIN_PASSWORD),
            "role": "admin",
        }
    )
    print(f"[OK] Inserted initial admin '{DEFAULT_ADMIN_EMAIL}'.")


def _utc_now():
    return datetime.now(timezone.utc)


def _upsert_seed_documents(collection, unique_key: str, docs) -> None:
    now = _utc_now()
    for doc in docs:
        key_val = doc[unique_key]
        payload = dict(doc)
        payload["updatedAt"] = now
        created_at = payload.pop("createdAt", now)
        collection.update_one(
            {unique_key: key_val},
            {"$set": payload, "$setOnInsert": {"createdAt": created_at}},
            upsert=True,
        )


def _seed_role_permissions(db) -> None:
    role_permissions = db[ROLE_PERMISSIONS_COLLECTION]
    now = _utc_now()
    for role_key, perm_keys in BUILTIN_ROLE_PERMISSIONS.items():
        for permission_key in perm_keys:
            role_permissions.update_one(
                {"roleKey": role_key, "permissionKey": permission_key},
                {
                    "$set": {
                        "roleKey": role_key,
                        "permissionKey": permission_key,
                        "updatedAt": now,
                    },
                    "$setOnInsert": {"createdAt": now},
                },
                upsert=True,
            )


def _seed_user_roles_from_existing_users(db) -> None:
    users = db[USERS_COLLECTION]
    user_roles = db[USER_ROLES_COLLECTION]
    now = _utc_now()
    for user in users.find({}, {"_id": 1, "role": 1}):
        role_key = normalize_role(user.get("role"), fallback=DEFAULT_REGISTRATION_ROLE)
        if role_key not in {"admin", "student"}:
            role_key = DEFAULT_REGISTRATION_ROLE
        user_roles.update_one(
            {"userId": user["_id"], "roleKey": role_key},
            {
                "$set": {
                    "userId": user["_id"],
                    "roleKey": role_key,
                    "updatedAt": now,
                },
                "$setOnInsert": {"createdAt": now, "assignedBy": "system-seed"},
            },
            upsert=True,
        )


def main() -> None:
    client, db = get_database()

    users_schema_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["email", "passwordHash", "role", "userName"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userName": {"bsonType": "string", "minLength": 2, "maxLength": 50},
                "email": {"bsonType": "string", "maxLength": 254, "pattern": "^.+@.+\\..+$"},
                "passwordHash": {"bsonType": "string", "minLength": 8, "maxLength": 512},
                "role": {"enum": ["admin", "student"]},
                "recentModules": {
                    "bsonType": "array",
                    "items": {
                        "bsonType": "object",
                        "required": ["moduleId", "title", "accessedAt"],
                        "properties": {
                            "moduleId": {"bsonType": "string", "minLength": 1},
                            "title": {"bsonType": "string", "minLength": 1},
                            "href": {"bsonType": "string"},
                            "accessedAt": {"bsonType": "date"},
                        },
                    },
                },
            },
        }
    }

    db.command(
        {
            "collMod": USERS_COLLECTION,
            "validator": users_schema_validator,
            "validationLevel": "strict",
            "validationAction": "error",
        }
    ) if USERS_COLLECTION in db.list_collection_names() else db.create_collection(
        USERS_COLLECTION, validator=users_schema_validator
    )

    db[USERS_COLLECTION].create_index([("email", ASCENDING)], unique=True)
    db[USERS_COLLECTION].create_index([("userName", ASCENDING)], unique=True, sparse=True)

    roles_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["roleKey", "name", "isSystem"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "roleKey": {"bsonType": "string", "minLength": 1},
                "name": {"bsonType": "string", "minLength": 1},
                "description": {"bsonType": "string"},
                "isSystem": {"bsonType": "bool"},
                "createdAt": {"bsonType": "date"},
                "updatedAt": {"bsonType": "date"},
            },
        }
    }
    if ROLES_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": ROLES_COLLECTION,
                "validator": roles_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(ROLES_COLLECTION, validator=roles_validator)
    db[ROLES_COLLECTION].create_index([("roleKey", ASCENDING)], unique=True)

    permissions_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["permissionKey", "resource", "action"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "permissionKey": {"bsonType": "string", "minLength": 1},
                "resource": {"bsonType": "string", "minLength": 1},
                "action": {"bsonType": "string", "minLength": 1},
                "description": {"bsonType": "string"},
                "createdAt": {"bsonType": "date"},
                "updatedAt": {"bsonType": "date"},
            },
        }
    }
    if PERMISSIONS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": PERMISSIONS_COLLECTION,
                "validator": permissions_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(PERMISSIONS_COLLECTION, validator=permissions_validator)
    db[PERMISSIONS_COLLECTION].create_index([("permissionKey", ASCENDING)], unique=True)

    user_roles_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["userId", "roleKey"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userId": {"bsonType": "objectId"},
                "roleKey": {"enum": _BUILTIN_ROLE_KEYS},
                "assignedBy": {"bsonType": "string"},
                "createdAt": {"bsonType": "date"},
                "updatedAt": {"bsonType": "date"},
            },
        }
    }
    if USER_ROLES_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": USER_ROLES_COLLECTION,
                "validator": user_roles_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(USER_ROLES_COLLECTION, validator=user_roles_validator)
    db[USER_ROLES_COLLECTION].create_index([("userId", ASCENDING), ("roleKey", ASCENDING)], unique=True)
    db[USER_ROLES_COLLECTION].create_index([("roleKey", ASCENDING), ("userId", ASCENDING)])

    role_permissions_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["roleKey", "permissionKey"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "roleKey": {"enum": _BUILTIN_ROLE_KEYS},
                "permissionKey": {"enum": _BUILTIN_PERMISSION_KEYS},
                "createdAt": {"bsonType": "date"},
                "updatedAt": {"bsonType": "date"},
            },
        }
    }
    if ROLE_PERMISSIONS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": ROLE_PERMISSIONS_COLLECTION,
                "validator": role_permissions_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(ROLE_PERMISSIONS_COLLECTION, validator=role_permissions_validator)
    db[ROLE_PERMISSIONS_COLLECTION].create_index(
        [("roleKey", ASCENDING), ("permissionKey", ASCENDING)],
        unique=True,
    )

    _ensure_initial_admin(db)
    _upsert_seed_documents(db[ROLES_COLLECTION], "roleKey", BUILTIN_ROLES)
    _upsert_seed_documents(db[PERMISSIONS_COLLECTION], "permissionKey", BUILTIN_PERMISSIONS)
    _seed_role_permissions(db)
    _seed_user_roles_from_existing_users(db)

    _ensure_roles_catalog(db)
    _ensure_user_profiles_collection(db)
    _ensure_audit_logs_collection(db)
    _backfill_user_profiles(db)

    learning_modules_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "moduleId",
                "title",
                "description",
                "status",
                "order",
                "isPublished",
                "sections",
            ],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "title": {"bsonType": "string", "minLength": 1},
                "description": {"bsonType": "string", "minLength": 1},
                "status": {"enum": ["active", "soon", "draft", "archived"]},
                "order": {"bsonType": "int"},
                "isPublished": {"bsonType": "bool"},
                "updatedBy": {"bsonType": "string"},
                "updatedAt": {"bsonType": "date"},
                "sections": {
                    "bsonType": "array",
                    "minItems": 1,
                    "items": {
                        "bsonType": "object",
                        "required": ["sectionId", "title", "content", "order"],
                        "properties": {
                            "sectionId": {"bsonType": "string", "minLength": 1},
                            "title": {"bsonType": "string", "minLength": 1},
                            "content": {"bsonType": "string", "minLength": 1},
                            "order": {"bsonType": "int"},
                            "updatedBy": {"bsonType": "string"},
                            "updatedAt": {"bsonType": "date"},
                        },
                    },
                },
            },
        }
    }

    if LEARNING_MODULES_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_MODULES_COLLECTION,
                "validator": learning_modules_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_MODULES_COLLECTION, validator=learning_modules_validator)

    questions_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["moduleId", "prompt", "type", "options", "correctOptionId"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "sectionId": {"bsonType": "string", "minLength": 1},
                "questionRole": {"enum": ["practice", "quiz"]},
                "order": {"bsonType": "int"},
                "prompt": {"bsonType": "string", "minLength": 1},
                "type": {"enum": ["single_choice"]},
                "options": {
                    "bsonType": "array",
                    "minItems": 2,
                    "items": {
                        "bsonType": "object",
                        "required": ["id", "label"],
                        "properties": {
                            "id": {"bsonType": "string", "minLength": 1},
                            "label": {"bsonType": "string", "minLength": 1},
                        },
                    },
                },
                "correctOptionId": {"bsonType": "string", "minLength": 1},
                "feedbackCorrect": {"bsonType": "string"},
                "feedbackIncorrect": {"bsonType": "string"},
            },
        }
    }

    if LEARNING_QUESTIONS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_QUESTIONS_COLLECTION,
                "validator": questions_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_QUESTIONS_COLLECTION, validator=questions_validator)

    attempts_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["userEmail", "moduleId", "questionId", "selectedOptionId", "correct", "submittedAt"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userEmail": {"bsonType": "string", "minLength": 3},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "questionId": {"bsonType": "objectId"},
                "selectedOptionId": {"bsonType": "string"},
                "correct": {"bsonType": "bool"},
                "submittedAt": {"bsonType": "date"},
                "quizSubmissionId": {"bsonType": "objectId"},
            },
        }
    }

    quiz_results_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "userEmail",
                "moduleId",
                "submittedAt",
                "graded",
                "correct",
                "incorrect",
                "scorePercent",
                "totalInModule",
                "answerCount",
            ],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userEmail": {"bsonType": "string", "minLength": 3},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "submittedAt": {"bsonType": "date"},
                "graded": {"bsonType": "int", "minimum": 0},
                "correct": {"bsonType": "int", "minimum": 0},
                "incorrect": {"bsonType": "int", "minimum": 0},
                "scorePercent": {"bsonType": "int", "minimum": 0, "maximum": 100},
                "totalInModule": {"bsonType": "int", "minimum": 0},
                "answerCount": {"bsonType": "int", "minimum": 0},
            },
        }
    }

    if LEARNING_QUESTION_ATTEMPTS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_QUESTION_ATTEMPTS_COLLECTION,
                "validator": attempts_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_QUESTION_ATTEMPTS_COLLECTION, validator=attempts_validator)

    if LEARNING_QUIZ_RESULTS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_QUIZ_RESULTS_COLLECTION,
                "validator": quiz_results_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_QUIZ_RESULTS_COLLECTION, validator=quiz_results_validator)

    learning_progress_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["userId", "moduleId", "lastSectionId", "updatedAt"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userId": {"bsonType": "objectId"},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "lastSectionId": {"bsonType": "string", "minLength": 1},
                "updatedAt": {"bsonType": "date"},
                "createdAt": {"bsonType": "date"},
                "sectionIdsSeen": {
                    "bsonType": "array",
                    "items": {"bsonType": "string", "minLength": 1},
                },
                "sectionIdsCompleted": {
                    "bsonType": "array",
                    "items": {"bsonType": "string", "minLength": 1},
                },
                "moduleCompletionPercent": {"bsonType": "int", "minimum": 0, "maximum": 100},
                "lastQuizScorePercent": {"bsonType": "int", "minimum": 0, "maximum": 100},
                "lastQuizSubmittedAt": {"bsonType": "date"},
            },
        }
    }

    if LEARNING_PROGRESS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_PROGRESS_COLLECTION,
                "validator": learning_progress_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_PROGRESS_COLLECTION, validator=learning_progress_validator)

    _ensure_learning_history_collection(db)

    db[LEARNING_QUESTIONS_COLLECTION].create_index([("moduleId", ASCENDING), ("order", ASCENDING)])
    db[LEARNING_MODULES_COLLECTION].create_index([("moduleId", ASCENDING)], unique=True)
    db[LEARNING_MODULES_COLLECTION].create_index([("order", ASCENDING), ("moduleId", ASCENDING)])
    db[LEARNING_MODULES_COLLECTION].create_index([("isPublished", ASCENDING), ("order", ASCENDING)])
    db[LEARNING_QUESTION_ATTEMPTS_COLLECTION].create_index(
        [("userEmail", ASCENDING), ("moduleId", ASCENDING), ("submittedAt", ASCENDING)]
    )
    db[LEARNING_QUESTION_ATTEMPTS_COLLECTION].create_index([("quizSubmissionId", ASCENDING)])
    db[LEARNING_QUIZ_RESULTS_COLLECTION].create_index(
        [("userEmail", ASCENDING), ("moduleId", ASCENDING), ("submittedAt", ASCENDING)]
    )
    db[LEARNING_PROGRESS_COLLECTION].create_index(
        [("userId", ASCENDING), ("moduleId", ASCENDING)],
        unique=True,
    )
    db[LEARNING_PROGRESS_COLLECTION].create_index([("userId", ASCENDING), ("updatedAt", ASCENDING)])

    qcoll = db[LEARNING_QUESTIONS_COLLECTION]
    refresh_questions = os.getenv("REFRESH_LEARNING_QUESTIONS", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    seeded = seed_all_builtin_learning_questions(qcoll, refresh=refresh_questions)
    total_q = sum(seeded.values())
    for mid, n in sorted(seeded.items()):
        action = "Refreshed" if refresh_questions and n else "Seeded"
        if n and qcoll.count_documents({"moduleId": mid}) == n:
            print(f"[OK] {action} {n} quiz question(s) for module '{mid}'.")
    if total_q:
        print(f"[OK] learning_questions: {total_q} question(s) across {len(seeded)} module(s).")
    elif not refresh_questions:
        existing_total = qcoll.count_documents({})
        if existing_total:
            print(f"[OK] learning_questions already has {existing_total} document(s); use REFRESH_LEARNING_QUESTIONS=1 to replace.")

    mcoll = db[LEARNING_MODULES_COLLECTION]
    for module in BUILTIN_LEARNING_MODULES:
        module_id = module.get("moduleId")
        if not module_id:
            continue
        row = dict(module)
        existing = mcoll.find_one({"moduleId": module_id})
        if existing:
            row["_id"] = existing["_id"]
            mcoll.replace_one({"_id": existing["_id"]}, row)
            print(f"[OK] Updated learning module '{module_id}'.")
        else:
            mcoll.insert_one(row)
            print(f"[OK] Seeded learning module '{module_id}'.")

    print(f"\nDatabase '{db.name}' is ready.")
    client.close()


if __name__ == "__main__":
    main()
