import hashlib
import logging
import re
from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

logger = logging.getLogger(__name__)

<<<<<<< Updated upstream
=======
USERNAME_MIN_LEN = 2
USERNAME_MAX_LEN = 50
# Practical format check (aligned with registration UI); local part + domain with dotted TLD.
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_USERNAME_RE = re.compile(r"^[a-z0-9_-]+$")

# New registrations always get this role; client cannot override (see create_user).
DEFAULT_REGISTRATION_ROLE = "student"
ALLOWED_ROLES = frozenset({"admin", "user", "student"})

>>>>>>> Stashed changes

def hash_password(password: Any) -> str:
    """Hash UTF-8 password; coerces to str so JSON numbers or odd types do not crash."""
    raw = "" if password is None else str(password)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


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
    return s[:40]


def _effective_username(payload: Dict[str, Any]) -> str:
    """userName from payload, else slug(name), else derived from email."""
    direct = _payload_username(payload)
    if direct:
        return direct
    name = _registration_full_name(payload)
    if name:
        slug = _slug_from_display_name(name)
        if len(slug) >= 2:
            return slug[:40]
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


def validate_new_user_payload(payload: Dict[str, Any]) -> Optional[str]:
    email_raw = str(payload.get("email", "")).strip()
    email = email_raw.lower()
    password = str(payload.get("password", ""))

    if not email_raw:
        return "email is required."
    if "@" not in email or "." not in email.split("@")[-1]:
        return "email is invalid."
    if not password:
        return "password is required."
    if len(password) < 8:
        return "password must be at least 8 characters."

    username = _effective_username(payload)
    if len(username) < 2:
        return "username must be at least 2 characters."

    return None


def create_user(users_collection: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    validation_error = validate_new_user_payload(payload)
    if validation_error:
        return {"ok": False, "status": 400, "error": validation_error}

    username = _effective_username(payload)
    plain_password = str(payload.get("password", ""))
    new_user = {
        "userName": username,
        "email": str(payload["email"]).strip().lower(),
        "passwordHash": hash_password(plain_password),
        # Role is server-assigned only; client payload role (if any) is ignored.
        "role": DEFAULT_REGISTRATION_ROLE,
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


def update_user(users_collection: Any, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        return {"ok": False, "status": 400, "error": "user_id is invalid."}

    updates: Dict[str, Any] = {}
    if "userName" in payload or "username" in payload:
        username = _payload_username(payload)
        if len(username) < 2:
            return {"ok": False, "status": 400, "error": "userName must be at least 2 characters."}
        updates["userName"] = username

    if "role" in payload:
        role = str(payload.get("role", "")).strip().lower()
        if role not in ALLOWED_ROLES:
            return {"ok": False, "status": 400, "error": "role must be admin, user, or student."}
        updates["role"] = role

    if "password" in payload:
        password = str(payload.get("password", ""))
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
    if user.get("userName") is not None:
        data["userName"] = user["userName"]
    return data
