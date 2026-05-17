"""User theme preference (dark / light) stored on ``user_profiles``."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from bson import ObjectId

VALID_THEMES = frozenset({"dark", "light"})
DEFAULT_THEME = "dark"


def normalize_theme(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    theme = value.strip().lower()
    return theme if theme in VALID_THEMES else None


def theme_from_profile(profile: Optional[Dict[str, Any]]) -> str:
    if not profile:
        return DEFAULT_THEME
    return normalize_theme(profile.get("theme")) or DEFAULT_THEME


def get_user_theme(profiles_collection: Any, user_id: Any) -> str:
    if profiles_collection is None or user_id is None:
        return DEFAULT_THEME
    profile = profiles_collection.find_one({"userId": user_id})
    return theme_from_profile(profile)


def set_user_theme(profiles_collection: Any, user_id: Any, theme: str) -> Dict[str, Any]:
    normalized = normalize_theme(theme)
    if normalized is None:
        return {"ok": False, "status": 400, "error": "theme must be dark or light."}
    if profiles_collection is None:
        return {"ok": False, "status": 503, "error": "profile store unavailable."}
    if user_id is None:
        return {"ok": False, "status": 404, "error": "user not found."}

    uid = user_id if isinstance(user_id, ObjectId) else ObjectId(str(user_id))
    now = datetime.now(timezone.utc)
    existing = profiles_collection.find_one({"userId": uid})
    if existing:
        profiles_collection.update_one(
            {"_id": existing["_id"]},
            {"$set": {"theme": normalized, "updatedAt": now}},
        )
    else:
        profiles_collection.insert_one(
            {
                "userId": uid,
                "preferredLanguage": "en",
                "theme": normalized,
                "createdAt": now,
                "updatedAt": now,
            }
        )
    return {"ok": True, "status": 200, "theme": normalized}
