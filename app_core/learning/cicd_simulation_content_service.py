"""Load and persist CI/CD simulation learning content (Mongo with in-memory fallback)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app_core.learning.cicd_simulation_defaults import (
    CICD_SIMULATION_CONTENT_KEY,
    build_default_cicd_simulation_content,
)

CONTENT_DOC_ID = "cicd_simulation_content"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_cicd_simulation_content(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge stored content with defaults so required keys always exist."""
    base = build_default_cicd_simulation_content()
    if not raw:
        return base

    merged = copy.deepcopy(base)
    if isinstance(raw.get("overview"), dict):
        merged["overview"].update(raw["overview"])
    if isinstance(raw.get("settings"), dict):
        merged["settings"].update(raw["settings"])
    if isinstance(raw.get("learnCards"), list) and raw["learnCards"]:
        merged["learnCards"] = raw["learnCards"]
    if isinstance(raw.get("quizQuestions"), list) and raw["quizQuestions"]:
        merged["quizQuestions"] = sorted(
            raw["quizQuestions"],
            key=lambda q: (q.get("order", 0), q.get("id", "")),
        )
    if isinstance(raw.get("stageOrder"), list) and raw["stageOrder"]:
        merged["stageOrder"] = raw["stageOrder"]
    merged["contentKey"] = raw.get("contentKey") or CICD_SIMULATION_CONTENT_KEY
    merged["updatedAt"] = raw.get("updatedAt")
    return merged


def get_cicd_simulation_content(collection: Any = None) -> Dict[str, Any]:
    """Return simulation content from Mongo or built-in defaults."""
    if collection is None:
        return build_default_cicd_simulation_content()
    doc = collection.find_one({"_id": CONTENT_DOC_ID})
    if not doc:
        return build_default_cicd_simulation_content()
    payload = dict(doc)
    payload.pop("_id", None)
    return normalize_cicd_simulation_content(payload)


def save_cicd_simulation_content(collection: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Upsert admin-edited simulation content."""
    normalized = normalize_cicd_simulation_content(payload)
    normalized["updatedAt"] = _utc_now_iso()
    payload = {"_id": CONTENT_DOC_ID, **normalized}
    if collection.find_one({"_id": CONTENT_DOC_ID}):
        collection.replace_one({"_id": CONTENT_DOC_ID}, payload)
    else:
        collection.insert_one(payload)
    return normalized


def validate_quiz_submission(
    content: Dict[str, Any],
    answers: Dict[str, str],
) -> Dict[str, Any]:
    """Grade quiz answers. Returns score and per-question results (without leaking answers early)."""
    questions: List[Dict[str, Any]] = content.get("quizQuestions") or []
    settings = content.get("settings") or {}
    pass_count = int(settings.get("quizPassCount") or 6)
    total = len(questions)
    correct = 0
    results: List[Dict[str, Any]] = []

    for question in questions:
        qid = str(question.get("id") or "")
        chosen = (answers.get(qid) or "").strip()
        expected = str(question.get("correctOptionId") or "")
        is_correct = bool(qid and chosen and chosen == expected)
        if is_correct:
            correct += 1
        results.append(
            {
                "questionId": qid,
                "correct": is_correct,
                "chosenOptionId": chosen,
                "correctOptionId": expected,
                "feedback": (
                    question.get("feedbackCorrect")
                    if is_correct
                    else question.get("feedbackIncorrect")
                ),
            }
        )

    return {
        "total": total,
        "correct": correct,
        "passCount": pass_count,
        "passed": correct >= pass_count if total else False,
        "results": results,
    }


def validate_stage_order(content: Dict[str, Any], order: List[str]) -> Dict[str, Any]:
    """Check whether the student ordered pipeline stages correctly."""
    expected = list(content.get("stageOrder") or [])
    normalized = [str(s).strip() for s in order if str(s).strip()]
    ok = normalized == expected
    settings = content.get("settings") or {}
    return {
        "correct": ok,
        "expectedCount": len(expected),
        "message": (
            settings.get("orderSuccessMessage")
            if ok
            else settings.get("orderHintIncorrect")
        ),
    }
