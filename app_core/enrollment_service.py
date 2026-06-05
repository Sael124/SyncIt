"""Enrollment requests, approvals, and student notifications for new courses."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app_core.user_service import enroll_student_in_module, normalize_role, student_enrolled_module_ids

REQUEST_PENDING = "pending"
REQUEST_APPROVED = "approved"
REQUEST_REJECTED = "rejected"

NOTIFICATION_NEW_COURSE = "new_course"
NOTIFICATION_ENROLLMENT_APPROVED = "enrollment_approved"
NOTIFICATION_ENROLLMENT_REJECTED = "enrollment_rejected"

NOTIFICATION_LINK_AVAILABLE_COURSES = "available_courses"
NOTIFICATION_LINK_LEARN_MODULE = "learn_module"
NOTIFICATION_LINK_LEARNING_MODULES = "learning_modules"

MAX_NOTIFICATIONS = 50


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _notification_id() -> str:
    return secrets.token_urlsafe(12)


def _student_users(users_collection: Any) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    found = users_collection.find({})
    if hasattr(found, "__iter__") and not isinstance(found, list):
        docs = list(found)
    else:
        docs = list(found or [])
    for doc in docs:
        if normalize_role(doc.get("role")) == "student":
            rows.append(doc)
    return rows


def get_enrollment_request(user: Optional[Dict[str, Any]], module_id: str) -> Optional[Dict[str, Any]]:
    if not user:
        return None
    mid = (module_id or "").strip()
    if not mid:
        return None
    requests = user.get("enrollmentRequests") or {}
    if not isinstance(requests, dict):
        return None
    row = requests.get(mid)
    return dict(row) if isinstance(row, dict) else None


def enrollment_request_status(user: Optional[Dict[str, Any]], module_id: str) -> Optional[str]:
    row = get_enrollment_request(user, module_id)
    if not row:
        return None
    status = (row.get("status") or "").strip().lower()
    return status or None


def list_student_notifications(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not user:
        return []
    rows = user.get("notifications") or []
    if not isinstance(rows, list):
        return []
    out: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        out.append(
            {
                "id": str(row.get("id") or ""),
                "type": str(row.get("type") or ""),
                "title": str(row.get("title") or ""),
                "message": str(row.get("message") or ""),
                "moduleId": str(row.get("moduleId") or ""),
                "read": bool(row.get("read")),
                "createdAt": row.get("createdAt"),
            }
        )
    out.sort(key=lambda row: row.get("createdAt") or "", reverse=True)
    return out


def notification_link_hint(note: Dict[str, Any]) -> str:
    """Stable route key for building a student notification deep link."""
    ntype = str(note.get("type") or "")
    module_id = str(note.get("moduleId") or "").strip()
    if ntype in (NOTIFICATION_NEW_COURSE, NOTIFICATION_ENROLLMENT_REJECTED):
        return NOTIFICATION_LINK_AVAILABLE_COURSES
    if module_id:
        return NOTIFICATION_LINK_LEARN_MODULE
    return NOTIFICATION_LINK_LEARNING_MODULES


def _append_notification(user: Dict[str, Any], *, ntype: str, title: str, message: str, module_id: str = "") -> Dict[str, Any]:
    rows = list(user.get("notifications") or [])
    note = {
        "id": _notification_id(),
        "type": ntype,
        "title": title,
        "message": message,
        "moduleId": (module_id or "").strip(),
        "read": False,
        "createdAt": _utc_now(),
    }
    rows.insert(0, note)
    user["notifications"] = rows[:MAX_NOTIFICATIONS]
    return note


def request_course_enrollment(
    users_collection: Any,
    *,
    user_email: str,
    module_id: str,
) -> Dict[str, Any]:
    email = str(user_email or "").strip().lower()
    module_id = str(module_id or "").strip()
    if not email:
        return {"ok": False, "status": 400, "error": "user_email is required."}
    if not module_id:
        return {"ok": False, "status": 400, "error": "moduleId is required."}

    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    enrolled = student_enrolled_module_ids(user)
    if module_id in enrolled:
        return {
            "ok": True,
            "status": 200,
            "data": {
                "moduleId": module_id,
                "requestStatus": REQUEST_APPROVED,
                "alreadyEnrolled": True,
            },
        }

    existing = get_enrollment_request(user, module_id)
    if existing and existing.get("status") == REQUEST_PENDING:
        return {
            "ok": True,
            "status": 200,
            "data": {
                "moduleId": module_id,
                "requestStatus": REQUEST_PENDING,
                "alreadyRequested": True,
            },
        }
    if existing and existing.get("status") == REQUEST_REJECTED:
        return {
            "ok": False,
            "status": 409,
            "error": "Your enrollment request was declined. Contact an admin for help.",
        }

    requests = dict(user.get("enrollmentRequests") or {})
    requests[module_id] = {
        "status": REQUEST_PENDING,
        "requestedAt": _utc_now(),
        "reviewedAt": None,
        "reviewedBy": None,
    }
    users_collection.update_one({"_id": user["_id"]}, {"$set": {"enrollmentRequests": requests}})
    return {
        "ok": True,
        "status": 201,
        "data": {
            "moduleId": module_id,
            "requestStatus": REQUEST_PENDING,
            "alreadyRequested": False,
        },
    }


def list_pending_enrollment_requests(users_collection: Any) -> List[Dict[str, Any]]:
    pending: List[Dict[str, Any]] = []
    for user in _student_users(users_collection):
        requests = user.get("enrollmentRequests") or {}
        if not isinstance(requests, dict):
            continue
        for module_id, row in requests.items():
            if not isinstance(row, dict):
                continue
            if (row.get("status") or "").lower() != REQUEST_PENDING:
                continue
            pending.append(
                {
                    "userId": str(user.get("_id") or ""),
                    "email": str(user.get("email") or ""),
                    "userName": str(user.get("userName") or ""),
                    "moduleId": str(module_id),
                    "requestedAt": row.get("requestedAt"),
                }
            )
    pending.sort(key=lambda row: (row.get("requestedAt") or "", row.get("email") or ""))
    return pending


def _load_user_by_id(users_collection: Any, user_id: str) -> Optional[Dict[str, Any]]:
    uid = str(user_id or "").strip()
    if not uid:
        return None
    try:
        from bson import ObjectId

        oid = ObjectId(uid)
    except Exception:
        return None
    return users_collection.find_one({"_id": oid})


def review_enrollment_request(
    users_collection: Any,
    *,
    user_id: str,
    module_id: str,
    approve: bool,
    reviewer_email: str,
) -> Dict[str, Any]:
    module_id = str(module_id or "").strip()
    if not module_id:
        return {"ok": False, "status": 400, "error": "moduleId is required."}

    user = _load_user_by_id(users_collection, user_id)
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    row = get_enrollment_request(user, module_id)
    if not row or row.get("status") != REQUEST_PENDING:
        return {"ok": False, "status": 404, "error": "pending enrollment request not found."}

    requests = dict(user.get("enrollmentRequests") or {})
    now = _utc_now()
    reviewer = (reviewer_email or "").strip()
    next_status = REQUEST_APPROVED if approve else REQUEST_REJECTED
    requests[module_id] = {
        **row,
        "status": next_status,
        "reviewedAt": now,
        "reviewedBy": reviewer,
    }

    refreshed = dict(user)
    refreshed["enrollmentRequests"] = requests
    if approve:
        enrolled = sorted(student_enrolled_module_ids(refreshed) | {module_id})
        refreshed["enrolledModules"] = enrolled
        _append_notification(
            refreshed,
            ntype=NOTIFICATION_ENROLLMENT_APPROVED,
            title="Enrollment approved",
            message=f"You can now open {module_id} in My Learning.",
            module_id=module_id,
        )
    else:
        _append_notification(
            refreshed,
            ntype=NOTIFICATION_ENROLLMENT_REJECTED,
            title="Enrollment request declined",
            message=f"Your request to join {module_id} was declined.",
            module_id=module_id,
        )

    users_collection.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "enrollmentRequests": refreshed.get("enrollmentRequests") or {},
                "notifications": refreshed.get("notifications") or [],
                **({"enrolledModules": refreshed["enrolledModules"]} if approve else {}),
            }
        },
    )
    return {
        "ok": True,
        "status": 200,
        "data": {
            "userId": str(user.get("_id") or ""),
            "moduleId": module_id,
            "requestStatus": next_status,
        },
    }


def mark_notification_read(
    users_collection: Any,
    *,
    user_email: str,
    notification_id: str,
) -> Dict[str, Any]:
    email = str(user_email or "").strip().lower()
    note_id = str(notification_id or "").strip()
    if not email or not note_id:
        return {"ok": False, "status": 400, "error": "notification id is required."}

    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    rows = list(user.get("notifications") or [])
    found = False
    for row in rows:
        if isinstance(row, dict) and str(row.get("id") or "") == note_id:
            row["read"] = True
            found = True
            break
    if not found:
        return {"ok": False, "status": 404, "error": "notification not found."}

    users_collection.update_one({"_id": user["_id"]}, {"$set": {"notifications": rows}})
    return {"ok": True, "status": 200, "data": {"id": note_id, "read": True}}


def mark_all_notifications_read(
    users_collection: Any,
    *,
    user_email: str,
) -> Dict[str, Any]:
    email = str(user_email or "").strip().lower()
    if not email:
        return {"ok": False, "status": 400, "error": "user email is required."}

    user = users_collection.find_one({"email": email})
    if not user:
        return {"ok": False, "status": 404, "error": "user not found."}

    rows = list(user.get("notifications") or [])
    marked = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        if not row.get("read"):
            row["read"] = True
            marked += 1

    users_collection.update_one({"_id": user["_id"]}, {"$set": {"notifications": rows}})
    return {
        "ok": True,
        "status": 200,
        "data": {"marked": marked, "unreadCount": 0},
    }


def notify_students_new_course(
    users_collection: Any,
    *,
    module_id: str,
    title: str,
    description: str = "",
) -> int:
    """Notify all students that a new course is available for enrollment requests."""
    mid = (module_id or "").strip()
    if not mid:
        return 0
    course_title = (title or mid).strip()
    summary = (description or "").strip()
    message = f"{course_title} is now available. Request access from Available courses."
    if summary:
        message = f"{course_title} — {summary} Request access from Available courses."

    notified = 0
    for user in _student_users(users_collection):
        enrolled = student_enrolled_module_ids(user)
        if mid in enrolled:
            continue
        refreshed = dict(user)
        _append_notification(
            refreshed,
            ntype=NOTIFICATION_NEW_COURSE,
            title="New course available",
            message=message,
            module_id=mid,
        )
        users_collection.update_one(
            {"_id": user["_id"]},
            {"$set": {"notifications": refreshed.get("notifications") or []}},
        )
        notified += 1
    return notified


def should_notify_catalog_course(*, previous_status: Optional[str], next_status: str) -> bool:
    prev = (previous_status or "draft").lower()
    nxt = (next_status or "draft").lower()
    return prev not in {"active", "soon"} and nxt in {"active", "soon"}
