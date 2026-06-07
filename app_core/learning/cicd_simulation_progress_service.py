"""Persist per-student CI/CD simulation learning progress."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

PROGRESS_DOC_PREFIX = "cicd_sim_progress:"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _progress_id(email: str) -> str:
    return PROGRESS_DOC_PREFIX + (email or "").strip().lower()


def build_quiz_attempt_snapshot(result: Dict[str, Any]) -> Dict[str, Any]:
    """Persist a safe summary of a quiz submission for later review in the UI."""
    results: List[Dict[str, Any]] = []
    for row in result.get("results") or []:
        if not isinstance(row, dict):
            continue
        results.append(
            {
                "questionId": str(row.get("questionId") or ""),
                "correct": bool(row.get("correct")),
                "chosenOptionId": str(row.get("chosenOptionId") or ""),
            }
        )
    return {
        "passed": bool(result.get("passed")),
        "correct": int(result.get("correct") or 0),
        "total": int(result.get("total") or 0),
        "passCount": int(result.get("passCount") or 0),
        "submittedAt": _utc_now_iso(),
        "results": results,
    }


def default_progress() -> Dict[str, Any]:
    return {
        "learnComplete": False,
        "learnCardIndex": 0,
        "quizComplete": False,
        "quizBestScore": 0,
        "quizLastAttempt": None,
        "orderComplete": False,
        "runUnlocked": False,
    }


def normalize_progress(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    base = default_progress()
    if not raw:
        return base
    for key in base:
        if key in raw:
            base[key] = raw[key]
    attempt = raw.get("quizLastAttempt")
    if isinstance(attempt, dict):
        base["quizLastAttempt"] = attempt
    elif attempt is None and "quizLastAttempt" in raw:
        base["quizLastAttempt"] = None
    base["runUnlocked"] = bool(base.get("orderComplete"))
    return base


def get_cicd_simulation_progress(collection: Any, email: str) -> Dict[str, Any]:
    if collection is None or not email:
        return default_progress()
    doc = collection.find_one({"_id": _progress_id(email)})
    if not doc:
        return default_progress()
    payload = dict(doc)
    payload.pop("_id", None)
    payload.pop("userEmail", None)
    return normalize_progress(payload)


def save_cicd_simulation_progress(
    collection: Any,
    email: str,
    updates: Dict[str, Any],
) -> Dict[str, Any]:
    current = get_cicd_simulation_progress(collection, email)
    current.update({k: v for k, v in updates.items() if k in default_progress()})
    current["updatedAt"] = _utc_now_iso()
    current["runUnlocked"] = bool(current.get("orderComplete"))
    if collection is not None and email:
        doc_id = _progress_id(email)
        payload = {"_id": doc_id, "userEmail": email.strip().lower(), **current}
        if collection.find_one({"_id": doc_id}):
            collection.replace_one({"_id": doc_id}, payload)
        else:
            collection.insert_one(payload)
    return normalize_progress(current)
