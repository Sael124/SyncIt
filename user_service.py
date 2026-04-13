import hashlib
from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def validate_new_user_payload(payload: Dict[str, Any]) -> Optional[str]:
    full_name = str(payload.get("fullName", "")).strip()
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))

    if len(full_name) < 2:
        return "fullName must be at least 2 characters."
    if "@" not in email or "." not in email.split("@")[-1]:
        return "email is invalid."
    if len(password) < 8:
        return "password must be at least 8 characters."

    return None


def create_user(users_collection: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    validation_error = validate_new_user_payload(payload)
    if validation_error:
        return {"ok": False, "status": 400, "error": validation_error}

    new_user = {
        "fullName": payload["fullName"].strip(),
        "email": payload["email"].strip().lower(),
        "passwordHash": hash_password(payload["password"]),
        # Role assignment is controlled by backend and defaults to user.
        "role": "user",
    }

    try:
        inserted = users_collection.insert_one(new_user)
    except DuplicateKeyError:
        return {"ok": False, "status": 409, "error": "email already exists."}

    created_user = users_collection.find_one({"_id": inserted.inserted_id})
    return {"ok": True, "status": 201, "data": serialize_user(created_user)}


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
    if "fullName" in payload:
        full_name = str(payload.get("fullName", "")).strip()
        if len(full_name) < 2:
            return {"ok": False, "status": 400, "error": "fullName must be at least 2 characters."}
        updates["fullName"] = full_name

    if "role" in payload:
        role = str(payload.get("role", "")).strip().lower()
        if role not in {"admin", "user"}:
            return {"ok": False, "status": 400, "error": "role must be admin or user."}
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

    return {"ok": True, "status": 200, "data": {"deleted": True, "id": user_id}}


def serialize_user(user: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "fullName": user["fullName"],
        "email": user["email"],
        "passwordHash": user["passwordHash"],
        "role": user["role"],
    }
