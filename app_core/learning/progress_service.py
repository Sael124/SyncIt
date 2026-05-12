"""Persist and read per-student learning position (module + section) for resume flows."""

from datetime import datetime, timezone
from typing import Any, Dict

from app_core.learning.modules_service import get_published_module


def upsert_student_section_progress(
    progress_collection: Any,
    modules_collection: Any,
    *,
    user_id: Any,
    module_id: str,
    section_id: str,
) -> Dict[str, Any]:
    """Validate module/section against published content, then upsert progress row."""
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

    now = datetime.now(timezone.utc)
    progress_collection.update_one(
        {"userId": user_id, "moduleId": mid},
        {
            "$set": {"lastSectionId": sid, "updatedAt": now},
            "$setOnInsert": {"userId": user_id, "moduleId": mid},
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

    return {
        "available": True,
        "moduleId": mid,
        "sectionId": sid,
        "moduleTitle": str(module.get("title") or "").strip(),
        "sectionTitle": section_title,
    }
