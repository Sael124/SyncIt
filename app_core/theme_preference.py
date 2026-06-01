"""Theme preference helpers for profile-backed dark/light mode."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

DEFAULT_THEME = "dark"
VALID_THEMES = {"dark", "light"}


def normalize_theme(value: Any) -> str | None:
    theme = str(value or "").strip().lower()
    if theme in VALID_THEMES:
        return theme
    return None


def theme_from_profile(profile: Any) -> str:
    if isinstance(profile, dict):
        theme = normalize_theme(profile.get("theme"))
        if theme:
            return theme
    return DEFAULT_THEME


def get_user_theme(profiles_collection: Any, user_id: Any) -> str:
    if profiles_collection is None or user_id is None:
        return DEFAULT_THEME
    try:
        profile = profiles_collection.find_one({"userId": user_id}) or {}
    except Exception:
        return DEFAULT_THEME
    return theme_from_profile(profile)


def set_user_theme(profiles_collection: Any, user_id: Any, theme: Any) -> str:
    normalized = normalize_theme(theme) or DEFAULT_THEME
    if profiles_collection is None or user_id is None:
        return normalized
    now = datetime.now(timezone.utc)
    existing = profiles_collection.find_one({"userId": user_id})
    if existing:
        profiles_collection.update_one(
            {"_id": existing["_id"]},
            {"$set": {"theme": normalized, "updatedAt": now}},
        )
    else:
        profiles_collection.insert_one(
            {
                "userId": user_id,
                "preferredLanguage": "en",
                "theme": normalized,
                "createdAt": now,
                "updatedAt": now,
            }
        )
    return normalized
