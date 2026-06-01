"""Append-only learner activity log (BSPMT3-102)."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app_core.learning.history_schema import LEARNING_HISTORY_EVENT_TYPES
from app_core.learning.modules_service import get_published_module

LEARNING_HISTORY_DEFAULT_LIMIT = 50
LEARNING_HISTORY_MAX_LIMIT = 100


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _section_title(module: Dict[str, Any], section_id: str) -> str:
    sid = (section_id or "").strip()
    for row in module.get("sections") or []:
        cand = str(row.get("sectionId") or row.get("id") or "").strip()
        if cand == sid:
            return str(row.get("title") or sid).strip() or sid
    return sid


def log_learning_activity(
    history_collection: Any,
    *,
    user_id: Any,
    user_email: str,
    event_type: str,
    title: str,
    detail: Optional[str] = None,
    module_id: Optional[str] = None,
    section_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    occurred_at: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Insert one learning-history event (append-only)."""
    email = str(user_email or "").strip().lower()
    event = str(event_type or "").strip()
    headline = str(title or "").strip()
    if user_id is None:
        return {"ok": False, "status": 400, "error": "user_id is required."}
    if not email:
        return {"ok": False, "status": 400, "error": "user_email is required."}
    if event not in LEARNING_HISTORY_EVENT_TYPES:
        return {"ok": False, "status": 400, "error": "event_type is not supported."}
    if not headline:
        return {"ok": False, "status": 400, "error": "title is required."}

    when = occurred_at or _utcnow()
    doc: Dict[str, Any] = {
        "userId": user_id,
        "userEmail": email,
        "eventType": event,
        "title": headline[:256],
        "occurredAt": when,
        "createdAt": _utcnow(),
    }
    mid = str(module_id or "").strip()
    sid = str(section_id or "").strip()
    if mid:
        doc["moduleId"] = mid
    if sid:
        doc["sectionId"] = sid
    if detail:
        doc["detail"] = str(detail).strip()[:512]
    if metadata:
        doc["metadata"] = dict(metadata)

    inserted = history_collection.insert_one(doc)
    return {"ok": True, "status": 201, "data": {"id": str(inserted.inserted_id)}}


def log_module_opened(
    history_collection: Any,
    *,
    user_id: Any,
    user_email: str,
    module_id: str,
    module_title: str,
) -> Dict[str, Any]:
    title = f"Opened {module_title or module_id}"
    return log_learning_activity(
        history_collection,
        user_id=user_id,
        user_email=user_email,
        event_type="module.opened",
        title=title,
        module_id=module_id,
        detail=module_title or None,
    )


def log_section_viewed(
    history_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
    user_email: str,
    module_id: str,
    section_id: str,
) -> Dict[str, Any]:
    module = get_published_module(modules_collection, module_id) or {}
    module_title = str(module.get("title") or module_id).strip()
    section_title = _section_title(module, section_id)
    return log_learning_activity(
        history_collection,
        user_id=user_id,
        user_email=user_email,
        event_type="section.viewed",
        title=f"Viewed {section_title} in {module_title}",
        module_id=module_id,
        section_id=section_id,
        detail=section_title,
    )


def log_progress_saved(
    history_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
    user_email: str,
    module_id: str,
    section_id: str,
) -> Dict[str, Any]:
    module = get_published_module(modules_collection, module_id) or {}
    module_title = str(module.get("title") or module_id).strip()
    section_title = _section_title(module, section_id)
    return log_learning_activity(
        history_collection,
        user_id=user_id,
        user_email=user_email,
        event_type="progress.saved",
        title=f"Progress saved in {module_title}",
        module_id=module_id,
        section_id=section_id,
        detail=section_title,
    )


def log_quiz_submitted(
    history_collection: Any,
    *,
    user_id: Any,
    user_email: str,
    module_id: str,
    module_title: str,
    score_percent: int,
    submission_id: Optional[str] = None,
) -> Dict[str, Any]:
    title = f"Submitted quiz in {module_title or module_id}"
    detail = f"Score {int(score_percent)}%"
    metadata: Dict[str, Any] = {"scorePercent": int(score_percent)}
    if submission_id:
        metadata["submissionId"] = submission_id
    return log_learning_activity(
        history_collection,
        user_id=user_id,
        user_email=user_email,
        event_type="quiz.submitted",
        title=title,
        module_id=module_id,
        detail=detail,
        metadata=metadata,
    )


def _format_occurred_at(value: Any) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat().replace("+00:00", "Z")
    return str(value or "")


def _serialize_history_row(row: Dict[str, Any]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "title": str(row.get("title") or ""),
        "at": _format_occurred_at(row.get("occurredAt")),
    }
    detail = str(row.get("detail") or "").strip()
    if detail:
        payload["detail"] = detail
    event_type = str(row.get("eventType") or "").strip()
    if event_type:
        payload["eventType"] = event_type
    module_id = str(row.get("moduleId") or "").strip()
    if module_id:
        payload["moduleId"] = module_id
    section_id = str(row.get("sectionId") or "").strip()
    if section_id:
        payload["sectionId"] = section_id
    return payload


def list_learning_history(
    history_collection: Any,
    *,
    user_id: Any,
    user_email: str,
    limit: int = LEARNING_HISTORY_DEFAULT_LIMIT,
) -> Dict[str, Any]:
    """Return a student's learning history newest-first for dashboard/API consumers."""
    email = str(user_email or "").strip().lower()
    if user_id is None:
        return {"ok": False, "status": 400, "error": "user_id is required."}
    if not email:
        return {"ok": False, "status": 400, "error": "user_email is required."}

    cap = max(1, min(int(limit), LEARNING_HISTORY_MAX_LIMIT))
    query = {"userId": user_id}
    cursor = history_collection.find(query, sort=[("occurredAt", -1)], limit=cap)
    rows = list(cursor) if cursor is not None else []

    history = [_serialize_history_row(row) for row in rows]
    return {"ok": True, "status": 200, "data": {"history": history}}
