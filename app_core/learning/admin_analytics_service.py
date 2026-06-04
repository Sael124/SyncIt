"""Staff-facing aggregates: one student's learning progress and quiz results."""

from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId

from app_core.learning.analytics_hours import attach_hours_to_progress
from app_core.learning.progress_service import build_student_learning_progress_payload
from app_core.learning.questions_service import get_quiz_result_detail, list_quiz_results_for_user
from app_core.user_service import get_user, role_is_learner, role_is_staff


def get_student_analytics_for_admin(
    users_collection: Any,
    *,
    user_id: str,
    progress_collection: Any,
    modules_collection: Any,
    quiz_results_collection: Any,
    profiles_collection: Any = None,
    history_collection: Any = None,
    quiz_limit: int = 50,
) -> Dict[str, Any]:
    """Return profile + progress + quiz summaries for a learner (admin/lecturer only)."""
    uid = (user_id or "").strip()
    if not uid:
        return {"ok": False, "status": 400, "error": "user_id is required."}

    user_result = get_user(users_collection, user_id=uid, email=None)
    if not user_result["ok"]:
        return user_result

    user_data = user_result["data"]
    role = str(user_data.get("role") or "")
    if role_is_staff(role):
        return {
            "ok": False,
            "status": 400,
            "error": "analytics are only available for student accounts.",
        }
    if not role_is_learner(role):
        return {"ok": False, "status": 400, "error": "analytics are only available for student accounts."}

    try:
        oid = ObjectId(uid)
    except InvalidId:
        return {"ok": False, "status": 400, "error": "user_id is invalid."}

    photo_url: Optional[str] = None
    if profiles_collection is not None:
        try:
            prof = profiles_collection.find_one({"userId": oid}) or {}
            photo_url = prof.get("photoUrl")
        except Exception:
            photo_url = None

    progress_payload = build_student_learning_progress_payload(
        progress_collection,
        modules_collection,
        user_id=oid,
    )

    email = str(user_data.get("email") or "").strip()
    quiz_result = list_quiz_results_for_user(
        quiz_results_collection,
        user_email=email,
        limit=quiz_limit,
    )
    if not quiz_result["ok"]:
        return quiz_result

    quiz_rows = (quiz_result.get("data") or {}).get("results") or []
    attach_hours_to_progress(
        progress_payload,
        quiz_rows,
        history_collection=history_collection,
        user_id=oid,
    )

    stats = {
        "lessonsCompleted": int(progress_payload.get("lessonsCompleted") or 0),
        "modulesStarted": int(progress_payload.get("modulesStarted") or 0),
        "overallProgressPercent": int(progress_payload.get("overallProgressPercent") or 0),
        "hoursTotal": float(progress_payload.get("hoursTotal") or 0),
        "quizzesSubmitted": len(quiz_rows),
    }

    activity: list = []
    if history_collection is not None:
        try:
            from app_core.learning.history_service import list_learning_history

            hist_result = list_learning_history(
                history_collection,
                user_id=oid,
                user_email=email,
                limit=quiz_limit,
            )
            if hist_result.get("ok"):
                activity = (hist_result.get("data") or {}).get("history") or []
        except Exception:
            activity = []

    return {
        "ok": True,
        "status": 200,
        "data": {
            "student": {
                "id": uid,
                "email": email,
                "userName": str(user_data.get("userName") or ""),
                "role": role,
                "photoUrl": photo_url,
            },
            "progress": progress_payload,
            "quizResults": quiz_rows,
            "stats": stats,
            "activity": activity,
        },
    }


def get_student_quiz_result_for_admin(
    users_collection: Any,
    *,
    user_id: str,
    submission_id: str,
    quiz_results_collection: Any,
    attempts_collection: Any,
) -> Dict[str, Any]:
    """Return one quiz submission detail for a learner (staff view)."""
    uid = (user_id or "").strip()
    if not uid:
        return {"ok": False, "status": 400, "error": "user_id is required."}

    user_result = get_user(users_collection, user_id=uid, email=None)
    if not user_result["ok"]:
        return user_result

    user_data = user_result["data"]
    role = str(user_data.get("role") or "")
    if role_is_staff(role) or not role_is_learner(role):
        return {
            "ok": False,
            "status": 400,
            "error": "quiz detail is only available for student accounts.",
        }

    email = str(user_data.get("email") or "").strip()
    return get_quiz_result_detail(
        quiz_results_collection,
        attempts_collection,
        user_email=email,
        submission_id=submission_id,
    )
