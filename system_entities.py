"""
Core persistence entities for SyncIt (MongoDB collections).

These mirror conventional relational concepts: reference data (roles), profiles (extension of
identity), and audit trails (who did what). Relationships are enforced with indexes and with
application logic; MongoDB does not enforce foreign keys. Length bounds and audit clipping align with ``integrity_rules``
and ``setup_sincit_db.py`` validators; role assignments can be checked against the ``roles`` catalog in
``user_service`` when a ``roles_collection`` handle is provided.

Entities and attributes
-----------------------

**users** (existing collection ``users``)
    Canonical identity and credentials: ``userName``, ``email``, ``passwordHash``, ``role``.
    Relationship: ``users.role`` matches ``roles.slug`` (logical FK).

**roles** (collection ``roles``)
    Reference catalog for assignable roles.
    - ``slug`` (str): stable key, aligned with ``users.role`` — ``admin``, ``student``.
    - ``label`` (str): human-readable title.
    - ``description`` (str): short explanation.
    - ``isSystem`` (bool): seeded roles that must not be removed casually.
    - ``sortOrder`` (int): display / iteration order.
    - ``createdAt`` (datetime).

**user_profiles** (collection ``user_profiles``)
    One-to-one extension of ``users`` for non-auth profile fields.
    - ``userId`` (ObjectId): references ``users._id`` (unique index — one profile per user).
    - ``displayName`` (str, optional): from registration ``name`` / ``fullName`` when provided.
    - ``preferredLanguage`` (str, optional): BCP 47-ish tag, default applied at insert time.
    - ``createdAt``, ``updatedAt`` (datetime).

**audit_logs** (collection ``audit_logs``)
    Append-only security / compliance trail.
    - ``action`` (str): namespaced verb, e.g. ``user.register``, ``session.login``.
    - ``resourceType`` (str): e.g. ``user``, ``session``.
    - ``resourceId`` (str, optional): typically hex ObjectId string of the affected resource.
    - ``actorUserId`` (ObjectId, optional): acting user when known (staff actions, logged-in user).
    - ``actorEmail`` (str, optional): denormalized for readable exports.
    - ``details`` (object, optional): small structured payload (no secrets).
    - ``ipAddress`` (str, optional): client IP when available.
    - ``createdAt`` (datetime).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError

from integrity_rules import (
    AUDIT_IP_MAX_LEN,
    clip_audit_action,
    clip_audit_resource_id,
    clip_audit_resource_type,
    clip_display_name,
)

logger = logging.getLogger(__name__)

DEFAULT_PROFILE_LANGUAGE = "en"


def display_name_from_registration_payload(payload: Dict[str, Any]) -> str:
    """Prefer ``name``, then legacy ``fullName``."""
    name_part = str(payload.get("name", "")).strip()
    if name_part:
        return name_part
    return str(payload.get("fullName", "")).strip()


def new_user_profile_document(user_id: ObjectId, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Build a ``user_profiles`` row for a newly inserted ``users`` document."""
    now = datetime.now(timezone.utc)
    doc: Dict[str, Any] = {
        "userId": user_id,
        "preferredLanguage": DEFAULT_PROFILE_LANGUAGE,
        "createdAt": now,
        "updatedAt": now,
    }
    display = clip_display_name(display_name_from_registration_payload(payload))
    if display:
        doc["displayName"] = display
    return doc


def _parse_optional_object_id(value: Any) -> Optional[ObjectId]:
    if value is None:
        return None
    if isinstance(value, ObjectId):
        return value
    s = str(value).strip()
    if not s:
        return None
    try:
        return ObjectId(s)
    except InvalidId:
        return None


def append_audit_log(
    audit_logs_collection: Any,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    actor_user_id: Any = None,
    actor_email: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Best-effort insert; failures are logged and do not raise."""
    try:
        doc: Dict[str, Any] = {
            "action": clip_audit_action(action),
            "resourceType": clip_audit_resource_type(resource_type),
            "createdAt": datetime.now(timezone.utc),
        }
        rid = clip_audit_resource_id(resource_id)
        if rid:
            doc["resourceId"] = rid
        oid = _parse_optional_object_id(actor_user_id)
        if oid is not None:
            doc["actorUserId"] = oid
        if actor_email:
            doc["actorEmail"] = actor_email.strip().lower()[:254]
        if details:
            doc["details"] = details
        if ip_address:
            doc["ipAddress"] = str(ip_address)[:AUDIT_IP_MAX_LEN]
        audit_logs_collection.insert_one(doc)
    except PyMongoError as exc:
        logger.warning("audit_logs insert failed (%s): %s", action, exc)
