import hashlib
import hmac
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from bson import ObjectId
from werkzeug.security import check_password_hash, generate_password_hash
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

from app_core.gmail_verification import (
    ACCOUNT_STATUS_PENDING,
    activate_registered_user,
    generate_verification_code,
    gmail_validation_error,
    normalize_gmail,
    store_register_verification,
    verification_expires_at,
    verify_register_code,
)
from app_core.integrity_rules import EMAIL_MAX_LEN, role_assignment_catalog_error
from app_core.system_entities import append_audit_log, new_user_profile_document

logger = logging.getLogger(__name__)

USERNAME_MIN_LEN = 2
USERNAME_MAX_LEN = 50
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_USERNAME_RE = re.compile(r"^[a-z0-9_-]+$")

DEFAULT_REGISTRATION_ROLE = "student"
ALLOWED_ROLES = frozenset({"admin", "student"})
LEGACY_ROLE_ALIASES = {"user": "student", "lecturer": "admin"}

DASHBOARD_STUDENT_PATH = "/dashboard/student"
DASHBOARD_ADMIN_PATH = "/dashboard/admin"

# Admin is the privileged staff role (legacy lecturer is normalized to admin).
PRIVILEGED_ROLES = frozenset({"admin"})
# Students are regular learners.
LEARNER_ROLES = frozenset({"student"})
RECENT_MODULES_LIMIT = 5


def role_is_staff(role: str) -> bool:
    return normalize_role(role) in PRIVILEGED_ROLES


def role_is_learner(role: str) -> bool:
    return normalize_role(role) in LEARNER_ROLES


def normalize_role(role: Any, fallback: str = DEFAULT_REGISTRATION_ROLE) -> str:
    """Map legacy role labels to current canonical roles."""
    r = str(role or "").strip().lower()
    if not r:
        return fallback
    return LEGACY_ROLE_ALIASES.get(r, r)


def _legacy_sha256_hex(password: Any) -> str:
    """Previous storage format (SHA-256 hex). Kept for verifying existing records."""
    raw = "" if password is None else str(password)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def hash_password(password: Any) -> str:
    """One-way hash for new or updated passwords (PBKDF2-SHA256 via Werkzeug)."""
    raw = "" if password is None else str(password)
    return generate_password_hash(raw, method="pbkdf2:sha256")


def verify_password(stored_hash: str, password: Any) -> bool:
    """Verify a plaintext password against a stored hash (Werkzeug or legacy SHA-256 hex)."""
    if not stored_hash:
        return False
    raw = "" if password is None else str(password)
    s = str(stored_hash).strip()
    if len(s) == 64 and all(c in "0123456789abcdef" for c in s.lower()):
        return hmac.compare_digest(s.lower(), _legacy_sha256_hex(raw))
    return check_password_hash(s, raw)


def dashboard_path_for_role(role: str) -> str:
    """URL path after login based on canonical role."""
    r = normalize_role(role)
    if r in PRIVILEGED_ROLES:
        return DASHBOARD_ADMIN_PATH
    return DASHBOARD_STUDENT_PATH


def _registration_full_name(payload: Dict[str, Any]) -> str:
    """Accept `name` (user-facing) or legacy `fullName`; first non-empty wins."""
    name_part = str(payload.get("name", "")).strip()
    if name_part:
        return name_part
    return str(payload.get("fullName", "")).strip()


def _slug_from_display_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "", name.strip().lower())
    return slug


def _default_username_from_email(email: str) -> str:
    """Stable handle from email when the client does not send userName."""
    e = email.strip().lower()
    chars = []
    for c in e:
        if c.isalnum():
            chars.append(c)
        elif c in "@._-+":
            chars.append("_")
    s = "".join(chars).strip("_")
    while "__" in s:
        s = s.replace("__", "_")
    if len(s) < 2:
        s = ("user_" + s).strip("_") if s else "user"
    return s[:USERNAME_MAX_LEN]


def _effective_username(payload: Dict[str, Any]) -> str:
    """userName from payload, else slug(name), else derived from email."""
    direct = _payload_username(payload)
    if direct:
        return direct
    name = _registration_full_name(payload)
    if name:
        slug = _slug_from_display_name(name)
        if len(slug) >= 2:
            return slug[:USERNAME_MAX_LEN]
    email = str(payload.get("email", "")).strip().lower()
    if email and "@" in email:
        return _default_username_from_email(email)
    return ""


def _payload_username(payload: Dict[str, Any]) -> str:
    if "userName" in payload and payload["userName"] is not None:
        return str(payload["userName"]).strip().lower()
    if "username" in payload and payload["username"] is not None:
        return str(payload["username"]).strip().lower()
    return ""


def _password_from_payload(payload: Dict[str, Any]) -> str:
    raw = payload.get("password")
    if raw is None:
        return ""
    return str(raw)


def _email_format_valid(email_raw: str) -> bool:
    e = email_raw.strip()
    if not e or " " in e:
        return False
    if len(e) > EMAIL_MAX_LEN:
        return False
    return bool(_EMAIL_RE.fullmatch(e))


def username_validation_error(username: str) -> Optional[str]:
    """Return API error text if username is invalid, else None."""
    u = (username or "").strip().lower()
    if not u:
        return "username is required."
    if len(u) < USERNAME_MIN_LEN:
        return "username must be at least 2 characters."
    if len(u) > USERNAME_MAX_LEN:
        return "username must be at most 50 characters."
    if not _USERNAME_RE.fullmatch(u):
        return "username may only contain letters, numbers, underscores, and hyphens."
    return None


def validate_admin_create_payload(payload: Dict[str, Any]) -> Optional[str]:
    """Required: email, role, password. Username from `userName` / `username`, or derived from `name` / email."""
    email_raw = str(payload.get("email", "")).strip()
    if not email_raw:
        return "email is required."
    if not _email_format_valid(email_raw):
        return "email is invalid."

    role = normalize_role(payload.get("role", ""), fallback="")
    if not role:
        return "role is required."
    if role not in ALLOWED_ROLES:
        return "role must be admin or student."

    password = _password_from_payload(payload)
    if not password:
        return "password is required."
    if len(password) < 8:
        return "password must be at least 8 characters."

    username = _effective_username(payload)
    err = username_validation_error(username)
    if err:
        return err
    return None


def _utc_now():
    return datetime.now(timezone.utc)


def _sync_user_role_mapping(user_roles_collection: Any, user_id: Any, role: str) -> None:
    """Best-effort sync from users.role to user_roles relationship table."""
    if user_roles_collection is None or user_id is None:
        return
    role_key = normalize_role(role)
    if role_key not in ALLOWED_ROLES:
        role_key = DEFAULT_REGISTRATION_ROLE
    now = _utc_now()
    try:
        if hasattr(user_roles_collection, "delete_many"):
            user_roles_collection.delete_many({"userId": user_id})
        user_roles_collection.update_one(
            {"userId": user_id, "roleKey": role_key},
            {
                "$set": {
                    "userId": user_id,
                    "roleKey": role_key,
                    "updatedAt": now,
                },
                "$setOnInsert": {"createdAt": now, "assignedBy": "system-sync"},
            },
            upsert=True,
        )
    except Exception as exc:
        logger.warning("user_roles sync failed for user_id=%s: %s", user_id, exc)


def _cleanup_user_role_mappings(user_roles_collection: Any, user_id: Any) -> None:
    """Best-effort cleanup for RBAC relationship rows after user deletion."""
    if user_roles_collection is None or user_id is None:
        return
    try:
        user_roles_collection.delete_many({"userId": user_id})
    except Exception as exc:
        logger.warning("user_roles cleanup failed for user_id=%s: %s", user_id, exc)


def admin_create_user(
    users_collection: Any,
    payload: Dict[str, Any],
    *,
    user_roles_collection: Any = None,
    profiles_collection: Any = None,
    audit_logs_collection: Any = None,
    audit_context: Optional[Dict[str, Any]] = None,
    roles_collection: Any = None,
) -> Dict[str, Any]:
    """Create a user with any allowed role (admin UI only)."""
    validation_error = validate_admin_create_payload(payload)
    if validation_error:
        return {"ok": False, "status": 400, "error": validation_error}

    username = _effective_username(payload)
    plain_password = _password_from_payload(payload)
    role = normalize_role(payload.get("role", ""))

    if roles_collection is not None:
        cerr = role_assignment_catalog_error(roles_collection, role)
        if cerr:
            return {"ok": False, "status": 400, "error": cerr}

    new_user = {
        "userName": username,
        "email": str(payload["email"]).strip().lower(),
        "passwordHash": hash_password(plain_password),
        "role": role,
    }

    try:
        inserted = users_collection.insert_one(new_user)
    except DuplicateKeyError:
        return {"ok": False, "status": 409, "error": "This email or username is already in use."}
    except OperationFailure as exc:
        logger.warning("Mongo insert validation or write failed: %s", exc)
        return {
            "ok": False,
            "status": 400,
            "error": "Could not save this account. The server may require an updated database setup (run python setup_sincit_db.py).",
        }
    except PyMongoError as exc:
        logger.exception("Mongo insert failed: %s", exc)
        return {"ok": False, "status": 503, "error": "Database error. Please try again in a moment."}

    if profiles_collection is not None:
        try:
            profiles_collection.insert_one(new_user_profile_document(inserted.inserted_id, payload))
        except PyMongoError as exc:
            logger.warning("user_profiles insert failed after admin create: %s", exc)

    if audit_logs_collection is not None:
        ctx = audit_context or {}
        append_audit_log(
            audit_logs_collection,
            action="user.admin_create",
            resource_type="user",
            resource_id=str(inserted.inserted_id),
            actor_user_id=ctx.get("actor_user_id"),
            actor_email=ctx.get("actor_email"),
            ip_address=ctx.get("ip_address"),
            details={"assigned_role": role},
        )

    created_user = users_collection.find_one({"_id": inserted.inserted_id})
    if not created_user:
        logger.error("insert_one succeeded but find_one returned no document for %s", inserted.inserted_id)
        return {"ok": False, "status": 500, "error": "User may have been created but could not be confirmed."}

    try:
        data = serialize_user(created_user)
    except (KeyError, TypeError) as exc:
        logger.exception("serialize_user failed: %s", exc)
        return {"ok": False, "status": 500, "error": "User saved but response could not be built."}

    _sync_user_role_mapping(user_roles_collection, created_user.get("_id"), data.get("role", ""))

    return {"ok": True, "status": 201, "data": data}


def validate_new_user_payload(payload: Dict[str, Any], *, require_gmail: bool = False) -> Optional[str]:
    email_raw = str(payload.get("email", "")).strip()

    if not email_raw:
        return "email is required."
    if require_gmail:
        gmail_err = gmail_validation_error(email_raw)
        if gmail_err:
            return gmail_err
    elif not _email_format_valid(email_raw):
        return "email is invalid."

    password = _password_from_payload(payload)
    if not password:
        return "password is required."
    if len(password) < 8:
        return "password must be at least 8 characters."

    username = _payload_username(payload)
    err = username_validation_error(username)
    if err:
        return err

    return None


def create_user(
    users_collection: Any,
    payload: Dict[str, Any],
    *,
    user_roles_collection: Any = None,
    profiles_collection: Any = None,
    audit_logs_collection: Any = None,
    request_audit: Optional[Dict[str, Any]] = None,
    roles_collection: Any = None,
    require_gmail: bool = False,
    require_verification: bool = False,
) -> Dict[str, Any]:
    """Public self-registration: always creates a student. Staff roles use admin flows only."""
    validation_error = validate_new_user_payload(payload, require_gmail=require_gmail)
    if validation_error:
        return {"ok": False, "status": 400, "error": validation_error}

    if roles_collection is not None:
        cerr = role_assignment_catalog_error(roles_collection, DEFAULT_REGISTRATION_ROLE)
        if cerr:
            return {"ok": False, "status": 400, "error": cerr}

    username = _payload_username(payload)
    plain_password = _password_from_payload(payload)
    email = normalize_gmail(str(payload["email"])) if require_gmail else str(payload["email"]).strip().lower()
    verification_code = str(payload.get("verificationCode") or "").strip()

    if require_verification:
        if not verification_code:
            return _begin_registration_verification(
                users_collection,
                email=email,
                username=username,
                plain_password=plain_password,
            )
        return _complete_registration_verification(
            users_collection,
            email=email,
            verification_code=verification_code,
            user_roles_collection=user_roles_collection,
            profiles_collection=profiles_collection,
            audit_logs_collection=audit_logs_collection,
            request_audit=request_audit,
            payload=payload,
        )

    new_user = {
        "userName": username,
        "email": email,
        "passwordHash": hash_password(plain_password),
        "role": DEFAULT_REGISTRATION_ROLE,
        "enrolledModules": [],
    }

    try:
        inserted = users_collection.insert_one(new_user)
    except DuplicateKeyError:
        return {"ok": False, "status": 409, "error": "This email is already registered."}
    except OperationFailure as exc:
        logger.warning("Mongo insert validation or write failed: %s", exc)
        return {
            "ok": False,
            "status": 400,
            "error": "Could not save this account. The server may require an updated database setup (run python setup_sincit_db.py).",
        }
    except PyMongoError as exc:
        logger.exception("Mongo insert failed: %s", exc)
        return {"ok": False, "status": 503, "error": "Database error. Please try again in a moment."}

    if profiles_collection is not None:
        try:
            profiles_collection.insert_one(new_user_profile_document(inserted.inserted_id, payload))
        except PyMongoError as exc:
            logger.warning("user_profiles insert failed after register: %s", exc)

    if audit_logs_collection is not None:
        ra = request_audit or {}
        append_audit_log(
            audit_logs_collection,
            action="user.register",
            resource_type="user",
            resource_id=str(inserted.inserted_id),
            ip_address=ra.get("ip_address"),
        )

    created_user = users_collection.find_one({"_id": inserted.inserted_id})
    if not created_user:
        logger.error("insert_one succeeded but find_one returned no document for %s", inserted.inserted_id)
        return {"ok": False, "status": 500, "error": "Account may have been created but could not be confirmed. Try signing in with your email."}

    try:
        data = serialize_user(created_user)
    except (KeyError, TypeError) as exc:
        logger.exception("serialize_user failed: %s", exc)
        return {"ok": False, "status": 500, "error": "Registration saved but response could not be built."}

    _sync_user_role_mapping(user_roles_collection, created_user.get("_id"), data.get("role", ""))

    return {"ok": True, "status": 201, "data": data}


def _begin_registration_verification(
    users_collection: Any,
    *,
    email: str,
    username: str,
    plain_password: str,
) -> Dict[str, Any]:
    existing = users_collection.find_one({"email": email})
    if existing and (existing.get("accountStatus") or "active") != ACCOUNT_STATUS_PENDING:
        return {"ok": False, "status": 409, "error": "This email is already registered."}

    code = generate_verification_code()
    expires_at = verification_expires_at()
    pending_doc = {
        "userName": username,
        "email": email,
        "passwordHash": hash_password(plain_password),
        "role": DEFAULT_REGISTRATION_ROLE,
        "enrolledModules": [],
    }

    try:
        if existing:
            users_collection.update_one({"_id": existing["_id"]}, {"$set": pending_doc})
            user_id = existing["_id"]
        else:
            inserted = users_collection.insert_one(pending_doc)
            user_id = inserted.inserted_id
    except DuplicateKeyError:
        return {"ok": False, "status": 409, "error": "This email or username is already in use."}
    except OperationFailure as exc:
        logger.warning("Mongo pending registration failed: %s", exc)
        return {
            "ok": False,
            "status": 400,
            "error": "Could not save this account. The server may require an updated database setup (run python setup_sincit_db.py).",
        }
    except PyMongoError as exc:
        logger.exception("Mongo pending registration failed: %s", exc)
        return {"ok": False, "status": 503, "error": "Database error. Please try again in a moment."}

    store_register_verification(users_collection, user_id=user_id, code=code, expires_at=expires_at)
    return {
        "ok": True,
        "status": 200,
        "data": {
            "requiresVerification": True,
            "email": email,
            "message": "Enter the 4-digit code sent to your Gmail inbox.",
        },
        "verificationCode": code,
    }


def _complete_registration_verification(
    users_collection: Any,
    *,
    email: str,
    verification_code: str,
    user_roles_collection: Any,
    profiles_collection: Any,
    audit_logs_collection: Any,
    request_audit: Optional[Dict[str, Any]],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    user = users_collection.find_one({"email": email})
    verify_err = verify_register_code(user, verification_code)
    if verify_err:
        status = 404 if not user else 400
        return {"ok": False, "status": status, "error": verify_err}

    activate_registered_user(users_collection, user["_id"])
    created_user = users_collection.find_one({"_id": user["_id"]})
    if not created_user:
        return {"ok": False, "status": 500, "error": "Account verified but could not be loaded."}

    if profiles_collection is not None:
        try:
            if not profiles_collection.find_one({"userId": created_user.get("_id")}):
                profiles_collection.insert_one(new_user_profile_document(created_user["_id"], payload))
        except PyMongoError as exc:
            logger.warning("user_profiles insert failed after register verify: %s", exc)

    if audit_logs_collection is not None:
        ra = request_audit or {}
        append_audit_log(
            audit_logs_collection,
            action="user.register",
            resource_type="user",
            resource_id=str(created_user["_id"]),
            ip_address=ra.get("ip_address"),
        )

    try:
        data = serialize_user(created_user)
    except (KeyError, TypeError) as exc:
        logger.exception("serialize_user failed: %s", exc)
        return {"ok": False, "status": 500, "error": "Registration saved but response could not be built."}

    _sync_user_role_mapping(user_roles_collection, created_user.get("_id"), data.get("role", ""))
    return {"ok": True, "status": 201, "data": data}


def get_user(users_collection: Any, user_id: Optional[str], email: Optional[str]) -> Dict[str, Any]:
    query: Dict[str, Any] = {}
    if user_id:
        try:
            query["_id"] = ObjectId(user_id)
        except InvalidId:
            return {"ok": False, "status": 400, "error": "user_id is invalid."}
    elif email:
        query["email"] = email.strip().lower()
    else:
        return {"ok": False, "status": 400, "error": "user_id or email is required."}

    user = users_collection.find_one(query)
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    return {"ok": True, "status": 200, "data": serialize_user(user)}


def authenticate_user(
    users_collection: Any,
    payload: Dict[str, Any],
    *,
    require_gmail: bool = False,
) -> Dict[str, Any]:
    """Verify email + password against the database; returns safe fields (no password hash)."""
    email_raw = str(payload.get("email", "")).strip()
    if not email_raw:
        return {"ok": False, "status": 400, "error": "email is required."}
    if require_gmail:
        gmail_err = gmail_validation_error(email_raw)
        if gmail_err:
            return {"ok": False, "status": 400, "error": gmail_err}
        email = normalize_gmail(email_raw)
    elif not _email_format_valid(email_raw):
        return {"ok": False, "status": 400, "error": "email is invalid."}
    else:
        email = email_raw.lower()

    password = _password_from_payload(payload)
    if not password:
        return {"ok": False, "status": 400, "error": "password is required."}

    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 401, "error": "invalid email or password."}

    if (user.get("accountStatus") or "active") == ACCOUNT_STATUS_PENDING:
        return {
            "ok": False,
            "status": 403,
            "error": "Verify your Gmail address before signing in. Check your inbox for the 4-digit code.",
        }

    stored = str(user.get("passwordHash", ""))
    if not verify_password(stored, password):
        return {"ok": False, "status": 401, "error": "invalid email or password."}

    role = normalize_role(user.get("role", DEFAULT_REGISTRATION_ROLE))
    if role not in ALLOWED_ROLES:
        role = DEFAULT_REGISTRATION_ROLE

    data: Dict[str, Any] = {
        "email": user.get("email", ""),
        "userName": user.get("userName", ""),
        "role": role,
        "redirect": dashboard_path_for_role(role),
        "id": str(user["_id"]),
    }
    return {"ok": True, "status": 200, "data": data}


def change_own_password(
    users_collection: Any,
    *,
    user_id: Any,
    current_password: str,
    new_password: str,
) -> Dict[str, Any]:
    """Verify the current password and persist a new hash for the signed-in user."""
    current = str(current_password or "").strip()
    new = str(new_password or "").strip()
    if not current:
        return {"ok": False, "status": 400, "error": "current password is required."}
    if not new:
        return {"ok": False, "status": 400, "error": "new password is required."}
    if len(new) < 8:
        return {"ok": False, "status": 400, "error": "password must be at least 8 characters."}
    if current == new:
        return {
            "ok": False,
            "status": 400,
            "error": "new password must be different from the current password.",
        }

    try:
        user = users_collection.find_one({"_id": user_id})
    except PyMongoError as exc:
        logger.exception("change_own_password lookup failed: %s", exc)
        return {"ok": False, "status": 503, "error": "database error."}

    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    stored = str(user.get("passwordHash", ""))
    if not verify_password(stored, current):
        return {"ok": False, "status": 401, "error": "current password is incorrect."}

    try:
        users_collection.update_one(
            {"_id": user["_id"]},
            {"$set": {"passwordHash": hash_password(new)}},
        )
    except PyMongoError as exc:
        logger.exception("change_own_password update failed: %s", exc)
        return {"ok": False, "status": 503, "error": "database error."}

    return {"ok": True, "status": 200}


def list_registered_users(users_collection: Any, current_email: str = "") -> Dict[str, Any]:
    """Return all users with email, userName, and role only (no password hash)."""
    try:
        cursor = users_collection.find({}, {"passwordHash": 0})
        docs = list(cursor)
    except PyMongoError as exc:
        logger.exception("list_registered_users failed: %s", exc)
        return {"ok": False, "status": 503, "error": "database error."}

    users = []
    for doc in docs:
        oid = doc.get("_id")
        users.append(
            {
                "id": str(oid) if oid is not None else "",
                "email": str(doc.get("email", "")),
                "userName": str(doc.get("userName", "")),
                "role": normalize_role(doc.get("role", DEFAULT_REGISTRATION_ROLE)),
            }
        )
    current_email_key = str(current_email or "").strip().lower()
    users.sort(
        key=lambda u: (
            0 if u["email"].lower() == current_email_key else 1,
            0 if role_is_staff(u["role"]) else 1,
            u["email"].lower(),
        )
    )
    admin_count = sum(1 for u in users if role_is_staff(u["role"]))
    student_count = sum(1 for u in users if role_is_learner(u["role"]))
    other = len(users) - admin_count - student_count
    if other > 0:
        student_count += other
    summary = {
        "total": len(users),
        "admins": admin_count,
        "students": student_count,
    }
    return {"ok": True, "status": 200, "data": {"users": users, "summary": summary}}


def update_user(
    users_collection: Any,
    user_id: str,
    payload: Dict[str, Any],
    *,
    user_roles_collection: Any = None,
    audit_logs_collection: Any = None,
    audit_context: Optional[Dict[str, Any]] = None,
    roles_collection: Any = None,
) -> Dict[str, Any]:
    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        return {"ok": False, "status": 400, "error": "user_id is invalid."}

    updates: Dict[str, Any] = {}
    if "userName" in payload or "username" in payload:
        username = _payload_username(payload)
        uerr = username_validation_error(username)
        if uerr:
            return {"ok": False, "status": 400, "error": uerr}
        dup_un = users_collection.find_one({"userName": username})
        if dup_un and dup_un.get("_id") != object_id:
            return {"ok": False, "status": 409, "error": "This username is already in use."}
        updates["userName"] = username

    if "email" in payload:
        new_email = str(payload.get("email", "")).strip().lower()
        if not new_email:
            return {"ok": False, "status": 400, "error": "email is required."}
        if not _email_format_valid(new_email):
            return {"ok": False, "status": 400, "error": "email is invalid."}
        dup_em = users_collection.find_one({"email": new_email})
        if dup_em and dup_em.get("_id") != object_id:
            return {"ok": False, "status": 409, "error": "This email is already in use."}
        updates["email"] = new_email

    if "role" in payload:
        role = normalize_role(payload.get("role", ""), fallback="")
        if role not in ALLOWED_ROLES:
            return {"ok": False, "status": 400, "error": "role must be admin or student."}
        if roles_collection is not None:
            cerr = role_assignment_catalog_error(roles_collection, role)
            if cerr:
                return {"ok": False, "status": 400, "error": cerr}
        updates["role"] = role

    if "password" in payload:
        password = _password_from_payload(payload)
        if len(password) < 8:
            return {"ok": False, "status": 400, "error": "password must be at least 8 characters."}
        updates["passwordHash"] = hash_password(password)

    if not updates:
        return {"ok": False, "status": 400, "error": "no valid fields to update."}

    result = users_collection.update_one({"_id": object_id}, {"$set": updates})
    if result.matched_count == 0:
        return {"ok": False, "status": 404, "error": "user not found."}

    if audit_logs_collection is not None:
        ctx = audit_context or {}
        append_audit_log(
            audit_logs_collection,
            action="user.update",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=ctx.get("actor_user_id"),
            actor_email=ctx.get("actor_email"),
            ip_address=ctx.get("ip_address"),
            details={"updated_fields": sorted(updates.keys())},
        )

    user = users_collection.find_one({"_id": object_id})
    _sync_user_role_mapping(user_roles_collection, object_id, (user or {}).get("role", ""))
    return {"ok": True, "status": 200, "data": serialize_user(user)}


def delete_user(
    users_collection: Any,
    user_id: str,
    *,
    user_roles_collection: Any = None,
    profiles_collection: Any = None,
    audit_logs_collection: Any = None,
    audit_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        return {"ok": False, "status": 400, "error": "user_id is invalid."}

    if audit_logs_collection is not None:
        ctx = audit_context or {}
        append_audit_log(
            audit_logs_collection,
            action="user.delete",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=ctx.get("actor_user_id"),
            actor_email=ctx.get("actor_email"),
            ip_address=ctx.get("ip_address"),
        )

    if profiles_collection is not None:
        try:
            profiles_collection.delete_one({"userId": object_id})
        except PyMongoError as exc:
            logger.warning("user_profiles delete failed: %s", exc)

    result = users_collection.delete_one({"_id": object_id})
    if result.deleted_count == 0:
        return {"ok": False, "status": 404, "error": "user not found."}

    _cleanup_user_role_mappings(user_roles_collection, object_id)

    return {"ok": True, "status": 200, "data": {"deleted": True}}


def serialize_user(user: Dict[str, Any]) -> Dict[str, Any]:
    if not user:
        raise ValueError("empty user document")
    data: Dict[str, Any] = {
        "email": user.get("email", ""),
        "passwordHash": user.get("passwordHash", ""),
        "role": normalize_role(user.get("role", DEFAULT_REGISTRATION_ROLE)),
    }
    oid = user.get("_id")
    if oid is not None:
        data["id"] = str(oid)
    if user.get("userName") is not None:
        data["userName"] = user["userName"]
    return data

def record_recent_module_access(
    users_collection: Any,
    *,
    user_email: str,
    module_id: str,
    module_title: str,
    module_href: str,
    limit: int = RECENT_MODULES_LIMIT,
) -> Dict[str, Any]:
    """Store most recent module access for a user (deduped, newest first, capped)."""
    email = str(user_email or "").strip().lower()
    module_id = str(module_id or "").strip()
    module_title = str(module_title or "").strip()
    module_href = str(module_href or "").strip()
    if not email:
        return {"ok": False, "status": 400, "error": "user_email is required."}
    if not module_id:
        return {"ok": False, "status": 400, "error": "module_id is required."}

    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    previous = list(user.get("recentModules") or [])
    previous = [item for item in previous if str((item or {}).get("moduleId", "")).strip() != module_id]
    fresh = {
        "moduleId": module_id,
        "title": module_title or module_id,
        "href": module_href,
        "accessedAt": datetime.now(timezone.utc),
    }
    recent = [fresh] + previous
    cap = max(1, int(limit))
    recent = recent[:cap]

    users_collection.update_one({"_id": user["_id"]}, {"$set": {"recentModules": recent}})
    return {"ok": True, "status": 200, "data": {"recentModules": recent}}


def list_recent_modules(users_collection: Any, *, user_email: str, limit: int = RECENT_MODULES_LIMIT) -> Dict[str, Any]:
    """Return user's recently accessed modules in newest-first order."""
    email = str(user_email or "").strip().lower()
    if not email:
        return {"ok": False, "status": 400, "error": "user_email is required."}
    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    recent = list(user.get("recentModules") or [])
    recent.sort(key=lambda row: row.get("accessedAt") or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    cap = max(1, int(limit))
    trimmed = recent[:cap]
    payload = []
    for row in trimmed:
        at = row.get("accessedAt")
        accessed = at.isoformat().replace("+00:00", "Z") if hasattr(at, "isoformat") else str(at or "")
        payload.append(
            {
                "moduleId": str(row.get("moduleId") or ""),
                "title": str(row.get("title") or ""),
                "href": str(row.get("href") or ""),
                "accessedAt": accessed,
            }
        )
    return {"ok": True, "status": 200, "data": {"recentModules": payload}}


def student_enrolled_module_ids(user: Optional[Dict[str, Any]]) -> set[str]:
    """Return module ids the student is enrolled in."""
    if not user:
        return set()
    return {
        str(module_id).strip()
        for module_id in (user.get("enrolledModules") or [])
        if str(module_id).strip()
    }


def is_student_enrolled_in_module(user: Optional[Dict[str, Any]], module_id: str) -> bool:
    return (module_id or "").strip() in student_enrolled_module_ids(user)


def enroll_student_in_module(
    users_collection: Any,
    *,
    user_email: str,
    module_id: str,
) -> Dict[str, Any]:
    email = str(user_email or "").strip().lower()
    module_id = str(module_id or "").strip()
    if not email:
        return {"ok": False, "status": 400, "error": "user_email is required."}
    if not module_id:
        return {"ok": False, "status": 400, "error": "moduleId is required."}

    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    enrolled = student_enrolled_module_ids(user)
    if module_id in enrolled:
        return {
            "ok": True,
            "status": 200,
            "data": {"moduleId": module_id, "alreadyEnrolled": True, "enrolledModules": sorted(enrolled)},
        }

    update = users_collection.update_one(
        {"_id": user["_id"]},
        {"$addToSet": {"enrolledModules": module_id}},
    )
    if update.matched_count == 0:
        return {"ok": False, "status": 404, "error": "user not found."}

    refreshed = users_collection.find_one({"_id": user["_id"]}) or user
    enrolled_ids = sorted(student_enrolled_module_ids(refreshed))
    return {
        "ok": True,
        "status": 200,
        "data": {"moduleId": module_id, "alreadyEnrolled": False, "enrolledModules": enrolled_ids},
    }
