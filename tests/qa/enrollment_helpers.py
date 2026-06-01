"""Shared helpers for QA tests that need enrolled learners."""

from __future__ import annotations


def enroll_modules(users_collection, email: str, *module_ids: str) -> None:
    """Mark module ids as enrolled for a test user (in-memory or Mongo)."""
    normalized = str(email or "").strip().lower()
    user = users_collection.find_one({"email": normalized})
    if not user:
        raise ValueError(f"user not found: {normalized}")
    enrolled = set(user.get("enrolledModules") or [])
    enrolled.update(str(mid).strip() for mid in module_ids if str(mid).strip())
    users_collection.update_one(
        {"_id": user["_id"]},
        {"$set": {"enrolledModules": sorted(enrolled)}},
    )


BUILTIN_MODULE_IDS = ("devops-intro", "git-collab", "cicd-lab", "jira-fundamentals")
