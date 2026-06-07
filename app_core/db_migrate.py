"""One-time migrations to the grouped SyncIt database layout."""

from __future__ import annotations

from typing import Any, Dict, List

from app_core.db_schema import (
    ACCESS_ROLES_COLLECTION,
    DEPRECATED_COLLECTIONS,
    LEGACY_COLLECTION_RENAMES,
    LMS_QUIZZES_COLLECTION,
)


def _rename_collection(db: Any, old_name: str, new_name: str) -> bool:
    if old_name == new_name:
        return False
    names = set(db.list_collection_names())
    if old_name not in names:
        return False
    if new_name not in names:
        db[old_name].rename(new_name)
        print(f"[OK] Renamed collection '{old_name}' → '{new_name}'.")
        return True

    try:
        old_count = db[old_name].count_documents({})
        new_count = db[new_name].count_documents({})
    except Exception:
        return False

    if old_count > 0 and new_count == 0:
        docs = list(db[old_name].find({}))
        if docs:
            db[new_name].insert_many(docs)
            print(
                f"[OK] Copied {len(docs)} document(s) from '{old_name}' to '{new_name}'."
            )
    return False


def _merge_role_permissions(db: Any) -> None:
    """Copy role_permissions rows into access_roles.permissionKeys."""
    names = set(db.list_collection_names())
    if "role_permissions" not in names or ACCESS_ROLES_COLLECTION not in names:
        return

    grants = db["role_permissions"]
    roles = db[ACCESS_ROLES_COLLECTION]
    by_role: Dict[str, List[str]] = {}
    for row in grants.find({}, {"roleKey": 1, "permissionKey": 1}):
        role_key = str(row.get("roleKey") or "").strip()
        perm_key = str(row.get("permissionKey") or "").strip()
        if not role_key or not perm_key:
            continue
        by_role.setdefault(role_key, [])
        if perm_key not in by_role[role_key]:
            by_role[role_key].append(perm_key)

    updated = 0
    for role_key, perm_keys in by_role.items():
        res = roles.update_one(
            {"roleKey": role_key},
            {"$set": {"permissionKeys": perm_keys}},
        )
        if res.matched_count:
            updated += 1
            continue
        res = roles.update_one(
            {"slug": role_key},
            {"$set": {"permissionKeys": perm_keys}},
        )
        if res.matched_count:
            updated += 1

    if updated:
        print(f"[OK] Merged permission keys into {updated} role document(s).")


def _merge_quiz_attempts(db: Any) -> None:
    """Embed learning_question_attempts rows into lms_quizzes.answers."""
    names = set(db.list_collection_names())
    if "learning_question_attempts" not in names or LMS_QUIZZES_COLLECTION not in names:
        return

    attempts = db["learning_question_attempts"]
    quizzes = db[LMS_QUIZZES_COLLECTION]
    merged = 0
    for quiz in quizzes.find({}, {"_id": 1, "answers": 1}):
        if quiz.get("answers"):
            continue
        sid = quiz.get("_id")
        rows = list(
            attempts.find({"quizSubmissionId": sid}).sort([("questionId", 1)])
        )
        if not rows:
            continue
        answers = []
        for row in rows:
            qid = row.get("questionId")
            answers.append(
                {
                    "questionId": qid,
                    "selectedOptionId": str(row.get("selectedOptionId") or ""),
                    "correct": bool(row.get("correct")),
                    "submittedAt": row.get("submittedAt"),
                }
            )
        quizzes.update_one({"_id": sid}, {"$set": {"answers": answers}})
        merged += 1

    if merged:
        print(f"[OK] Embedded quiz answers for {merged} submission(s).")


def _drop_deprecated_collections(db: Any) -> None:
    names = set(db.list_collection_names())
    for name in DEPRECATED_COLLECTIONS:
        if name not in names:
            continue
        # Only drop legacy RBAC / attempt collections after migration targets exist.
        if name in {"permissions", "role_permissions", "user_roles", "learning_question_attempts"}:
            db.drop_collection(name)
            print(f"[OK] Dropped deprecated collection '{name}'.")
        elif name in LEGACY_COLLECTION_RENAMES and LEGACY_COLLECTION_RENAMES[name] in names:
            db.drop_collection(name)
            print(f"[OK] Dropped legacy collection '{name}'.")


def migrate_database_layout(db: Any) -> None:
    """Rename legacy collections, merge data, and drop obsolete tables."""
    print("[..] Organising database layout…")

    for old_name, new_name in LEGACY_COLLECTION_RENAMES.items():
        _rename_collection(db, old_name, new_name)

    _merge_role_permissions(db)
    _merge_quiz_attempts(db)
    _drop_deprecated_collections(db)

    active = sorted(
        name
        for name in db.list_collection_names()
        if not name.startswith("system.")
    )
    print(f"[OK] Active collections ({len(active)}): {', '.join(active)}")
