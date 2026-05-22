"""Persist and read per-student learning position (module + section) for resume flows."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app_core.learning.modules_service import get_published_module, list_published_modules


def _dt_iso_z(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    return None


def build_student_learning_progress_payload(
    progress_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
) -> Dict[str, Any]:
    """Aggregate learner progress across published modules (dashboard + GET progress API)."""
    published = list_published_modules(modules_collection)
    progress_by_mid: Dict[str, Dict[str, Any]] = {}
    if progress_collection is not None and user_id is not None:
        try:
            cur = progress_collection.find({"userId": user_id})
        except Exception:
            cur = []
        for doc in cur or []:
            if not isinstance(doc, dict):
                continue
            mid = str(doc.get("moduleId") or "").strip()
            if mid:
                progress_by_mid[mid] = doc

    by_module: List[Dict[str, Any]] = []
    sum_pct = 0
    lessons_done = 0
    modules_started = 0
    n = len(published)

    for m in published:
        mid = str(m.get("id") or "").strip()
        pm = get_published_module(modules_collection, mid) if mid else None
        total_sec = len((pm or {}).get("sections") or [])
        doc = progress_by_mid.get(mid)
        pct = 0
        seen = 0
        completed_count = 0
        last_sid: Optional[str] = None
        quiz_pct: Optional[int] = None
        last_active: Optional[str] = None
        if isinstance(doc, dict):
            completed_ids = list(doc.get("sectionIdsCompleted") or [])
            seen = len(doc.get("sectionIdsSeen") or [])
            completed_count = len(completed_ids)
            if total_sec > 0:
                pct = min(100, int(100 * completed_count / total_sec))
            else:
                pct = 0
            ls = str(doc.get("lastSectionId") or "").strip()
            last_sid = ls or None
            q = doc.get("lastQuizScorePercent")
            if isinstance(q, int):
                quiz_pct = max(0, min(100, q))
            last_active = _dt_iso_z(doc.get("updatedAt"))
            modules_started += 1
        lessons_done += completed_count
        sum_pct += pct
        by_module.append(
            {
                "moduleId": mid,
                "title": str(m.get("title") or ""),
                "status": str(m.get("status") or ""),
                "sectionCount": total_sec,
                "sectionsSeenCount": seen,
                "sectionsCompletedCount": completed_count,
                "completionPercent": pct,
                "lastSectionId": last_sid,
                "lastQuizScorePercent": quiz_pct,
                "lastActiveAt": last_active,
            }
        )

    overall = round(sum_pct / n) if n else 0
    return {
        "overallProgressPercent": overall,
        "modulesStarted": modules_started,
        "lessonsCompleted": lessons_done,
        "byModule": by_module,
    }


def upsert_student_section_progress(
    progress_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
    module_id: str,
    section_id: str,
) -> Dict[str, Any]:
    """Validate module/section against published content, then upsert progress row.

    Stored fields support resume (last section), continuity (createdAt, distinct
    sections seen), coverage (moduleCompletionPercent), and optional quiz snapshots
    (lastQuizScorePercent / lastQuizSubmittedAt) updated when quizzes are submitted.
    """
    mid = (module_id or "").strip()
    sid = (section_id or "").strip()
    if not mid or not sid:
        return {"ok": False, "status": 400, "error": "moduleId and sectionId are required."}

    module = get_published_module(modules_collection, mid)
    if not module:
        return {"ok": False, "status": 404, "error": "module not found."}

    section_ok = False
    for s in module.get("sections") or []:
        sid_candidate = str(s.get("sectionId") or s.get("id") or "").strip()
        if sid_candidate == sid:
            section_ok = True
            break
    if not section_ok:
        return {"ok": False, "status": 400, "error": "section not found in module."}

    sections = module.get("sections") or []
    total_sections = len(sections)
    now = datetime.now(timezone.utc)

    existing = progress_collection.find_one({"userId": user_id, "moduleId": mid})
    prev_seen: list = []
    if isinstance(existing, dict):
        prev_seen = list(existing.get("sectionIdsSeen") or [])
    section_ids_seen = list(dict.fromkeys(prev_seen + [sid]))
    prev_completed: list = []
    if isinstance(existing, dict):
        prev_completed = list(existing.get("sectionIdsCompleted") or [])
    if total_sections > 0:
        module_completion_percent = min(
            100, int(100 * len(prev_completed) / total_sections)
        )
    else:
        module_completion_percent = 0

    progress_collection.update_one(
        {"userId": user_id, "moduleId": mid},
        {
            "$set": {
                "lastSectionId": sid,
                "updatedAt": now,
                "sectionIdsSeen": section_ids_seen,
                "moduleCompletionPercent": module_completion_percent,
            },
            "$setOnInsert": {"userId": user_id, "moduleId": mid, "createdAt": now},
        },
        upsert=True,
    )
    return {"ok": True, "status": 200}


def mark_student_section_completed(
    progress_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
    module_id: str,
    section_id: str,
) -> Dict[str, Any]:
    """Record that the learner finished a section (Next or quiz), not merely opened it."""
    mid = (module_id or "").strip()
    sid = (section_id or "").strip()
    if not mid or not sid:
        return {"ok": False, "status": 400, "error": "moduleId and sectionId are required."}

    module = get_published_module(modules_collection, mid)
    if not module:
        return {"ok": False, "status": 404, "error": "module not found."}

    section_ok = False
    for s in module.get("sections") or []:
        sid_candidate = str(s.get("sectionId") or s.get("id") or "").strip()
        if sid_candidate == sid:
            section_ok = True
            break
    if not section_ok:
        return {"ok": False, "status": 400, "error": "section not found in module."}

    sections = module.get("sections") or []
    total_sections = len(sections)
    now = datetime.now(timezone.utc)

    existing = progress_collection.find_one({"userId": user_id, "moduleId": mid})
    prev_completed: list = []
    prev_seen: list = []
    if isinstance(existing, dict):
        prev_completed = list(existing.get("sectionIdsCompleted") or [])
        prev_seen = list(existing.get("sectionIdsSeen") or [])
    section_ids_completed = list(dict.fromkeys(prev_completed + [sid]))
    section_ids_seen = list(dict.fromkeys(prev_seen + [sid]))

    if total_sections > 0:
        module_completion_percent = min(
            100, int(100 * len(section_ids_completed) / total_sections)
        )
    else:
        module_completion_percent = 0

    progress_collection.update_one(
        {"userId": user_id, "moduleId": mid},
        {
            "$set": {
                "lastSectionId": sid,
                "updatedAt": now,
                "sectionIdsSeen": section_ids_seen,
                "sectionIdsCompleted": section_ids_completed,
                "moduleCompletionPercent": module_completion_percent,
            },
            "$setOnInsert": {"userId": user_id, "moduleId": mid, "createdAt": now},
        },
        upsert=True,
    )
    return {"ok": True, "status": 200}


def build_resume_snapshot(
    progress_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
) -> Dict[str, Any]:
    """Latest progress for student: titles + ids for dashboard / deep links."""
    doc = progress_collection.find_one({"userId": user_id}, sort=[("updatedAt", -1)])
    if not doc:
        return {"available": False}

    mid = str(doc.get("moduleId") or "").strip()
    sid = str(doc.get("lastSectionId") or "").strip()
    if not mid or not sid:
        return {"available": False}

    module = get_published_module(modules_collection, mid)
    if not module:
        return {"available": False}

    section_title = ""
    for s in module.get("sections") or []:
        cand = str(s.get("sectionId") or s.get("id") or "").strip()
        if cand == sid:
            section_title = str(s.get("title") or "").strip()
            break

    if not section_title:
        return {"available": False}

    seen = list(doc.get("sectionIdsSeen") or [])
    completed = list(doc.get("sectionIdsCompleted") or [])
    lesson_step = "quiz" if sid in seen and sid not in completed else "read"

    return {
        "available": True,
        "moduleId": mid,
        "sectionId": sid,
        "moduleTitle": str(module.get("title") or "").strip(),
        "sectionTitle": section_title,
        "lessonStep": lesson_step,
    }
