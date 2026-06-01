"""Helpers to read and edit learning modules from MongoDB collections."""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

EDITABLE_STATUSES = {"active", "soon", "draft", "archived"}
CATALOG_STATUSES = frozenset({"active", "soon"})
MODULE_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _apply_publish_state(doc: Dict[str, Any]) -> None:
    """Active/soon courses are visible in the student catalog."""
    status = (doc.get("status") or "draft").lower()
    doc["isPublished"] = status in CATALOG_STATUSES


def _module_projection() -> Dict[str, int]:
    return {
        "_id": 0,
        "moduleId": 1,
        "title": 1,
        "description": 1,
        "status": 1,
        "order": 1,
        "isPublished": 1,
        "sections": 1,
    }


def _to_nav_module(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": doc.get("moduleId", ""),
        "title": doc.get("title", ""),
        "description": doc.get("description", ""),
        "status": doc.get("status", "draft"),
    }


def _sort_sections(sections: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    rows = list(sections or [])
    rows.sort(key=lambda row: (row.get("order", 0), row.get("sectionId", "")))
    return rows


def _to_page_module(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": doc.get("moduleId", ""),
        "title": doc.get("title", ""),
        "description": doc.get("description", ""),
        "status": doc.get("status", "draft"),
        "isPublished": bool(doc.get("isPublished")),
        "materialsOnly": bool(doc.get("materialsOnly")),
        "sections": [
            {
                "id": section.get("sectionId", ""),
                "title": section.get("title", ""),
                "content": section.get("content", ""),
            }
            for section in _sort_sections(doc.get("sections"))
            if section.get("sectionId")
        ],
    }


def list_published_modules(modules_collection: Any) -> List[Dict[str, Any]]:
    cursor = modules_collection.find(
        {"status": {"$in": list(CATALOG_STATUSES)}},
        projection=_module_projection(),
    ).sort([("order", 1), ("moduleId", 1)])
    return [_to_nav_module(doc) for doc in cursor if doc.get("moduleId")]


def list_available_courses(modules_collection: Any) -> List[Dict[str, Any]]:
    """Published catalog entries students can browse and enroll in."""
    cursor = modules_collection.find(
        {"status": {"$in": list(CATALOG_STATUSES)}},
        projection=_module_projection(),
    ).sort([("order", 1), ("moduleId", 1)])
    return [_to_nav_module(doc) for doc in cursor if doc.get("moduleId")]


def get_enrollable_module(modules_collection: Any, module_id: str) -> Optional[Dict[str, Any]]:
    mid = (module_id or "").strip()
    if not mid:
        return None
    doc = modules_collection.find_one(
        {
            "moduleId": mid,
            "status": "active",
        },
        projection=_module_projection(),
    )
    if not doc:
        return None
    return _to_nav_module(doc)


def get_published_module(modules_collection: Any, module_id: str) -> Optional[Dict[str, Any]]:
    mid = (module_id or "").strip()
    if not mid:
        return None
    doc = modules_collection.find_one(
        {"moduleId": mid, "status": {"$in": list(CATALOG_STATUSES)}},
        projection=_module_projection(),
    )
    if not doc:
        return None
    return _to_page_module(doc)


def list_all_modules_for_admin(modules_collection: Any) -> List[Dict[str, Any]]:
    cursor = modules_collection.find({}, projection=_module_projection()).sort([("order", 1), ("moduleId", 1)])
    return [_to_page_module(doc) for doc in cursor if doc.get("moduleId")]


def _normalize_sections(raw_sections: Any) -> Optional[List[Dict[str, Any]]]:
    if not isinstance(raw_sections, list) or not raw_sections:
        return None
    normalized: List[Dict[str, Any]] = []
    seen_ids = set()
    for row in raw_sections:
        if not isinstance(row, dict):
            return None
        section_id = (row.get("sectionId") or row.get("id") or "").strip()
        title = (row.get("title") or "").strip()
        content = (row.get("content") or "").strip()
        order = row.get("order")
        if not section_id or not title or not content or not isinstance(order, int) or order < 0:
            return None
        if section_id in seen_ids:
            return None
        seen_ids.add(section_id)
        normalized.append(
            {
                "sectionId": section_id,
                "title": title,
                "content": content,
                "order": order,
            }
        )
    normalized.sort(key=lambda section: (section["order"], section["sectionId"]))
    return normalized


def update_module_content(
    modules_collection: Any,
    module_id: str,
    payload: Dict[str, Any],
    actor_email: str,
) -> Dict[str, Any]:
    mid = (module_id or "").strip()
    if not mid:
        return {"ok": False, "status": 400, "error": "module_id is required."}

    existing = modules_collection.find_one({"moduleId": mid})
    if not existing:
        return {"ok": False, "status": 404, "error": "module not found."}
    if not isinstance(payload, dict):
        return {"ok": False, "status": 400, "error": "payload must be a JSON object."}

    updates: Dict[str, Any] = {}
    if "title" in payload:
        title = (payload.get("title") or "").strip()
        if not title:
            return {"ok": False, "status": 400, "error": "title must be a non-empty string."}
        updates["title"] = title
    if "description" in payload:
        description = (payload.get("description") or "").strip()
        if not description:
            return {"ok": False, "status": 400, "error": "description must be a non-empty string."}
        updates["description"] = description
    if "status" in payload:
        status = (payload.get("status") or "").strip().lower()
        if status not in EDITABLE_STATUSES:
            return {"ok": False, "status": 400, "error": "status must be active, soon, draft, or archived."}
        updates["status"] = status
    if "isPublished" in payload:
        is_published = payload.get("isPublished")
        if not isinstance(is_published, bool):
            return {"ok": False, "status": 400, "error": "isPublished must be a boolean."}
        updates["isPublished"] = is_published
    if "order" in payload:
        order = payload.get("order")
        if not isinstance(order, int) or order < 0:
            return {"ok": False, "status": 400, "error": "order must be a non-negative integer."}
        updates["order"] = order
    if "sections" in payload:
        sections = _normalize_sections(payload.get("sections"))
        if sections is None:
            return {"ok": False, "status": 400, "error": "sections must be a non-empty list of valid section objects."}
        updates["sections"] = sections

    if not updates:
        return {"ok": False, "status": 400, "error": "No editable fields were provided."}

    now = datetime.now(timezone.utc)
    updates["updatedBy"] = (actor_email or "").strip()
    updates["updatedAt"] = now
    if "sections" in updates:
        for section in updates["sections"]:
            section["updatedBy"] = updates["updatedBy"]
            section["updatedAt"] = now

    next_doc = dict(existing)
    next_doc.update(updates)
    _apply_publish_state(next_doc)
    modules_collection.replace_one({"_id": existing["_id"]}, next_doc)
    return {"ok": True, "status": 200, "data": _to_page_module(next_doc)}


def _next_module_order(modules_collection: Any) -> int:
    cursor = modules_collection.find({}, projection={"order": 1})
    max_order = -1
    for doc in cursor:
        order = doc.get("order")
        if isinstance(order, int) and order > max_order:
            max_order = order
    return max_order + 1


def create_module_content(
    modules_collection: Any,
    payload: Dict[str, Any],
    actor_email: str,
) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "status": 400, "error": "payload must be a JSON object."}

    module_id = (payload.get("moduleId") or "").strip().lower()
    if not module_id:
        return {"ok": False, "status": 400, "error": "moduleId is required."}
    if not MODULE_ID_RE.match(module_id):
        return {
            "ok": False,
            "status": 400,
            "error": "moduleId must use lowercase letters, numbers, and hyphens only.",
        }
    if modules_collection.find_one({"moduleId": module_id}):
        return {"ok": False, "status": 409, "error": "A module with this id already exists."}

    title = (payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "status": 400, "error": "title must be a non-empty string."}
    description = (payload.get("description") or "").strip()
    if not description:
        return {"ok": False, "status": 400, "error": "description must be a non-empty string."}

    status = (payload.get("status") or "draft").strip().lower()
    if status not in EDITABLE_STATUSES:
        return {"ok": False, "status": 400, "error": "status must be active, soon, draft, or archived."}

    sections = _normalize_sections(payload.get("sections"))
    if sections is None:
        return {"ok": False, "status": 400, "error": "sections must be a non-empty list of valid section objects."}

    order = payload.get("order")
    if order is None:
        order = _next_module_order(modules_collection)
    elif not isinstance(order, int) or order < 0:
        return {"ok": False, "status": 400, "error": "order must be a non-negative integer."}

    now = datetime.now(timezone.utc)
    actor = (actor_email or "").strip()
    for section in sections:
        section["updatedBy"] = actor
        section["updatedAt"] = now

    doc = {
        "moduleId": module_id,
        "title": title,
        "description": description,
        "status": status,
        "order": order,
        "isPublished": False,
        "materialsOnly": bool(payload.get("materialsOnly", False)),
        "sections": sections,
        "createdBy": actor,
        "createdAt": now,
        "updatedBy": actor,
        "updatedAt": now,
    }
    _apply_publish_state(doc)
    inserted = modules_collection.insert_one(doc)
    doc["_id"] = inserted.inserted_id
    return {"ok": True, "status": 201, "data": _to_page_module(doc)}


def delete_module_content(
    modules_collection: Any,
    module_id: str,
    *,
    questions_collection: Any = None,
    progress_collection: Any = None,
    quizzes_collection: Any = None,
    users_collection: Any = None,
) -> Dict[str, Any]:
    """Remove a module and related learning data for that module id."""
    mid = (module_id or "").strip()
    if not mid:
        return {"ok": False, "status": 400, "error": "module_id is required."}

    existing = modules_collection.find_one({"moduleId": mid})
    if not existing:
        return {"ok": False, "status": 404, "error": "module not found."}

    if questions_collection is not None:
        questions_collection.delete_many({"moduleId": mid})
    if progress_collection is not None:
        progress_collection.delete_many({"moduleId": mid})
    if quizzes_collection is not None:
        quizzes_collection.delete_many({"moduleId": mid})
    if users_collection is not None:
        users_collection.update_many(
            {"enrolledModules": mid},
            {"$pull": {"enrolledModules": mid}},
        )
        users_collection.update_many(
            {},
            {"$pull": {"recentModules": {"moduleId": mid}}},
        )
        users_collection.update_many(
            {f"enrollmentRequests.{mid}": {"$exists": True}},
            {"$unset": {f"enrollmentRequests.{mid}": ""}},
        )

    modules_collection.delete_one({"_id": existing["_id"]})
    return {"ok": True, "status": 200, "data": {"id": mid, "deleted": True}}

