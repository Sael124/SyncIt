import hashlib
import hmac
import logging
import re
from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

logger = logging.getLogger(__name__)

USERNAME_MIN_LEN = 2
USERNAME_MAX_LEN = 50
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_USERNAME_RE = re.compile(r"^[a-z0-9_-]+$")

DEFAULT_REGISTRATION_ROLE = "student"
# Roles that may be chosen during self-registration (form field `accountType`, or `role` when student/lecturer).
SELF_REGISTRATION_ROLES = frozenset({"student", "lecturer"})
ALLOWED_ROLES = frozenset({"admin", "user", "student", "lecturer"})

DASHBOARD_STUDENT_PATH = "/dashboard/student"
DASHBOARD_ADMIN_PATH = "/dashboard/admin"

# Lecturers use the same privileges and dashboard as admins (course staff).
PRIVILEGED_ROLES = frozenset({"admin", "lecturer"})


def hash_password(password: Any) -> str:
    """Hash UTF-8 password; coerces to str so JSON numbers or odd types do not crash."""
    raw = "" if password is None else str(password)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def dashboard_path_for_role(role: str) -> str:
    """URL path after login; lecturers share the admin dashboard."""
    r = (role or "").strip().lower()
    if r in PRIVILEGED_ROLES:
        return DASHBOARD_ADMIN_PATH
    return DASHBOARD_STUDENT_PATH


def _self_registration_role(payload: Dict[str, Any]) -> str:
    """Role stored for a new sign-up: `accountType` wins, else `role` if student/lecturer, else default."""
    at = payload.get("accountType")
    if at is not None and str(at).strip():
        return str(at).strip().lower()
    r = payload.get("role")
    if r is not None and str(r).strip():
        rl = str(r).strip().lower()
        if rl in SELF_REGISTRATION_ROLES:
            return rl
    return DEFAULT_REGISTRATION_ROLE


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

    role = str(payload.get("role", "")).strip().lower()
    if not role:
        return "role is required."
    if role not in ALLOWED_ROLES:
        return "role must be admin, user, student, or lecturer."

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


def admin_create_user(users_collection: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create a user with any allowed role (admin / lecturer UI only)."""
    validation_error = validate_admin_create_payload(payload)
    if validation_error:
        return {"ok": False, "status": 400, "error": validation_error}

    username = _effective_username(payload)
    plain_password = _password_from_payload(payload)
    role = str(payload.get("role", "")).strip().lower()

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

    created_user = users_collection.find_one({"_id": inserted.inserted_id})
    if not created_user:
        logger.error("insert_one succeeded but find_one returned no document for %s", inserted.inserted_id)
        return {"ok": False, "status": 500, "error": "User may have been created but could not be confirmed."}

    try:
        data = serialize_user(created_user)
    except (KeyError, TypeError) as exc:
        logger.exception("serialize_user failed: %s", exc)
        return {"ok": False, "status": 500, "error": "User saved but response could not be built."}

    return {"ok": True, "status": 201, "data": data}


def validate_new_user_payload(payload: Dict[str, Any]) -> Optional[str]:
    email_raw = str(payload.get("email", "")).strip()

    if not email_raw:
        return "email is required."
    if not _email_format_valid(email_raw):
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

    at = payload.get("accountType")
    if at is not None and str(at).strip():
        if str(at).strip().lower() not in SELF_REGISTRATION_ROLES:
            return "account type must be student or lecturer."

    return None


def create_user(users_collection: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    validation_error = validate_new_user_payload(payload)
    if validation_error:
        return {"ok": False, "status": 400, "error": validation_error}

    username = _payload_username(payload)
    plain_password = _password_from_payload(payload)
    reg_role = _self_registration_role(payload)
    if reg_role not in SELF_REGISTRATION_ROLES:
        reg_role = DEFAULT_REGISTRATION_ROLE

    new_user = {
        "userName": username,
        "email": str(payload["email"]).strip().lower(),
        "passwordHash": hash_password(plain_password),
        "role": reg_role,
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

    created_user = users_collection.find_one({"_id": inserted.inserted_id})
    if not created_user:
        logger.error("insert_one succeeded but find_one returned no document for %s", inserted.inserted_id)
        return {"ok": False, "status": 500, "error": "Account may have been created but could not be confirmed. Try signing in with your email."}

    try:
        data = serialize_user(created_user)
    except (KeyError, TypeError) as exc:
        logger.exception("serialize_user failed: %s", exc)
        return {"ok": False, "status": 500, "error": "Registration saved but response could not be built."}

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


def authenticate_user(users_collection: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Verify email + password against the database; returns safe fields (no password hash)."""
    email_raw = str(payload.get("email", "")).strip()
    if not email_raw:
        return {"ok": False, "status": 400, "error": "email is required."}
    if not _email_format_valid(email_raw):
        return {"ok": False, "status": 400, "error": "email is invalid."}

    password = _password_from_payload(payload)
    if not password:
        return {"ok": False, "status": 400, "error": "password is required."}

    user = users_collection.find_one({"email": email_raw.lower()})
    if not user:
        return {"ok": False, "status": 401, "error": "invalid email or password."}

    stored = str(user.get("passwordHash", ""))
    candidate = hash_password(password)
    if not hmac.compare_digest(stored, candidate):
        return {"ok": False, "status": 401, "error": "invalid email or password."}

    role = str(user.get("role", DEFAULT_REGISTRATION_ROLE)).strip().lower()
    if role not in ALLOWED_ROLES:
        role = DEFAULT_REGISTRATION_ROLE

    data: Dict[str, Any] = {
        "email": user.get("email", ""),
        "userName": user.get("userName", ""),
        "role": role,
        "redirect": dashboard_path_for_role(role),
    }
    return {"ok": True, "status": 200, "data": data}


def list_registered_users(users_collection: Any) -> Dict[str, Any]:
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
                "role": str(doc.get("role", DEFAULT_REGISTRATION_ROLE)).strip().lower(),
            }
        )
    users.sort(key=lambda u: u["email"].lower())
    return {"ok": True, "status": 200, "data": {"users": users}}


def update_user(users_collection: Any, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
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
        role = str(payload.get("role", "")).strip().lower()
        if role not in ALLOWED_ROLES:
            return {"ok": False, "status": 400, "error": "role must be admin, user, student, or lecturer."}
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

    user = users_collection.find_one({"_id": object_id})
    return {"ok": True, "status": 200, "data": serialize_user(user)}


def delete_user(users_collection: Any, user_id: str) -> Dict[str, Any]:
    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        return {"ok": False, "status": 400, "error": "user_id is invalid."}

    result = users_collection.delete_one({"_id": object_id})
    if result.deleted_count == 0:
        return {"ok": False, "status": 404, "error": "user not found."}

    return {"ok": True, "status": 200, "data": {"deleted": True}}


def serialize_user(user: Dict[str, Any]) -> Dict[str, Any]:
    if not user:
        raise ValueError("empty user document")
    data: Dict[str, Any] = {
        "email": user.get("email", ""),
        "passwordHash": user.get("passwordHash", ""),
        "role": user.get("role", DEFAULT_REGISTRATION_ROLE),
    }
    oid = user.get("_id")
    if oid is not None:
        data["id"] = str(oid)
    if user.get("userName") is not None:
        data["userName"] = user["userName"]
    return data
