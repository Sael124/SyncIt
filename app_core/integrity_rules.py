"""
Application-level integrity rules and limits aligned with MongoDB validators in ``setup_sincit_db.py``.

MongoDB cannot enforce foreign keys; we validate role assignments against the ``roles`` catalog when
``roles_collection`` is available (production paths through ``create_app``).
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

# --- String bounds (keep in sync with setup_sincit_db.py $jsonSchema) ---
EMAIL_MAX_LEN = 254
DISPLAY_NAME_MAX_LEN = 200
PASSWORD_HASH_STORE_MAX_LEN = 512
AUDIT_ACTION_MAX_LEN = 128
AUDIT_RESOURCE_TYPE_MAX_LEN = 64
AUDIT_RESOURCE_ID_MAX_LEN = 64
AUDIT_IP_MAX_LEN = 45


def clip_audit_action(action: str) -> str:
    s = str(action or "").strip()
    return s[:AUDIT_ACTION_MAX_LEN]


def clip_audit_resource_type(resource_type: str) -> str:
    s = str(resource_type or "").strip()
    return s[:AUDIT_RESOURCE_TYPE_MAX_LEN]


def clip_audit_resource_id(resource_id: Optional[str]) -> Optional[str]:
    if resource_id is None:
        return None
    s = str(resource_id).strip()
    return s[:AUDIT_RESOURCE_ID_MAX_LEN] if s else None


def clip_display_name(name: str) -> str:
    return str(name or "").strip()[:DISPLAY_NAME_MAX_LEN]


def role_assignment_catalog_error(roles_collection: Any, canonical_role_slug: str) -> Optional[str]:
    """
    Ensure ``canonical_role_slug`` exists in ``roles``. Returns a user-facing error message when it
    does not, ``None`` when valid. On transient DB errors, returns a generic retry message.
    """
    try:
        n = roles_collection.count_documents({"slug": canonical_role_slug}, limit=1)
    except PyMongoError as exc:
        logger.warning("roles catalog lookup failed: %s", exc)
        return "Could not verify roles against the catalog. Please try again."
    if n < 1:
        return "This role is not defined in the system catalog. Run database setup or contact support."
    return None

