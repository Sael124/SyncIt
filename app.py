from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from flask import (
    Flask,
    Response,
    current_app,
    g,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    stream_with_context,
    url_for,
)
from werkzeug.utils import secure_filename

from app_core.db import InMemoryDbManager, MongoConnectionManager, resolve_database_name
from app_core.db_schema import DB_GROUPS, all_active_collections
from bson import ObjectId
from bson.errors import InvalidId

from app_core.email_delivery import send_plain_email, send_verification_code_email, smtp_status_message
from app_core.enrollment_service import (
    NOTIFICATION_LINK_AVAILABLE_COURSES,
    NOTIFICATION_LINK_LEARN_MODULE,
    NOTIFICATION_LINK_LEARNING_MODULES,
    enrollment_request_status,
    list_pending_enrollment_requests,
    list_student_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    notification_link_hint,
    notify_students_new_course,
    request_course_enrollment,
    review_enrollment_request,
    should_notify_catalog_course,
)
from app_core.learning.admin_analytics_service import (
    get_student_analytics_for_admin,
    get_student_quiz_result_for_admin,
)
from app_core.learning.questions_service import (
    evaluate_practice_answers,
    evaluate_submission,
    get_quiz_result_detail,
    list_questions_for_admin,
    list_questions_for_module,
    list_quiz_results_for_user,
    practice_section_ids_for_module,
    replace_questions_for_module,
)
from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.modules_service import (
    create_module_content,
    delete_module_content,
    get_enrollable_module,
    get_published_module,
    list_all_modules_for_admin,
    list_available_courses,
    list_published_modules,
    update_module_content,
)
from app_core.learning.history_service import (
    LEARNING_HISTORY_DEFAULT_LIMIT,
    list_learning_history,
    log_module_opened,
    log_quiz_submitted,
    log_section_viewed,
)
from app_core.learning.ai_chat_service import get_chat_response
from app_core.learning.cicd_simulation_content_service import (
    get_cicd_simulation_content,
    save_cicd_simulation_content,
    validate_quiz_submission,
    validate_stage_order,
)
from app_core.learning.cicd_simulation_progress_service import (
    build_quiz_attempt_snapshot,
    default_progress,
    get_cicd_simulation_progress,
    normalize_progress,
    save_cicd_simulation_progress,
)
from app_core.learning.cicd_simulation_service import (
    get_simulation_summary,
    run_pipeline_simulation,
)
from app_core.learning.analytics_hours import attach_hours_to_progress
from app_core.learning.progress_service import (
    PROGRESS_STATUS_NOT_STARTED,
    PROGRESS_STATUS_SOON,
    attach_progress_status_to_modules,
    build_module_phase_progress,
    build_resume_snapshot,
    build_student_learning_progress_payload,
    first_incomplete_lesson_section_id,
    lesson_page_context,
    lessons_phase_entry,
    mark_student_lesson_completed,
    mark_student_practice_completed,
    mark_student_section_completed,
    module_resume_href,
    upsert_student_section_progress,
)
from app_core.system_entities import append_audit_log
from app_core.theme_preference import (
    DEFAULT_THEME,
    get_user_theme,
    normalize_theme,
    theme_from_profile,
)
from app_core.gmail_verification import (
    gmail_required,
    normalize_gmail,
    registration_verification_required,
)
from app_core.nav_context import build_syncit_nav, resolve_active_nav
from app_core.user_service import (
    DEFAULT_REGISTRATION_ROLE,
    PRIVILEGED_ROLES,
    admin_create_user,
    authenticate_user,
    change_own_password,
    create_user,
    delete_user,
    enroll_student_in_module,
    get_user,
    hash_password,
    is_student_enrolled_in_module,
    list_recent_modules,
    list_registered_users,
    normalize_role,
    record_recent_module_access,
    student_enrolled_module_ids,
    update_user,
)

logger = logging.getLogger(__name__)

THEME_COOKIE = "syncit_theme"
THEME_COOKIE_MAX_AGE = 60 * 60 * 24 * 365

ROLE_FALLBACK_PERMISSIONS = {
    "student": {"dashboard.view_student", "modules.view", "modules.navigate"},
    "admin": {
        "dashboard.view_admin",
        "dashboard.view_student",
        "users.read",
        "users.write",
        "modules.view",
        "modules.navigate",
    },
}

# Display titles for learning module ids (aligned with `/learn/<module_id>`).
LEARNING_MODULE_TITLES = {
    "syncit-vision": "SYNCIT product vision",
    "devops-intro": "DevOps fundamentals",
    "git-collab": "Git collaboration",
    "cicd-lab": "CI/CD pipeline lab",
    "platform-mvp": "SYNCIT platform features",
}

THEME_COOKIE = "syncit_theme"
THEME_COOKIE_MAX_AGE = 60 * 60 * 24 * 365
PASSWORD_RESET_TOKEN_BYTES = 24
PASSWORD_RESET_TTL = timedelta(hours=1)
PROGRESS_STATUS_SOON = "soon"
PROGRESS_STATUS_NOT_STARTED = "not_started"
PROGRESS_STATUS_IN_PROGRESS = "in_progress"
PROGRESS_STATUS_COMPLETED = "completed"


def create_app(
    users_collection: Any = None,
    db_manager: Any = None,
    user_profiles_collection: Any = None,
    audit_logs_collection: Any = None,
    roles_collection: Any = None,
    learning_modules_collection: Any = None,
    learning_questions_collection: Any = None,
    learning_question_attempts_collection: Any = None,
    learning_quiz_results_collection: Any = None,
    learning_progress_collection: Any = None,
    learning_history_collection: Any = None,
    cicd_simulation_collection: Any = None,
) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.url_map.strict_slashes = False
    app.secret_key = os.environ.get(
        "FLASK_SECRET_KEY",
        os.environ.get("SECRET_KEY", "dev-flask-secret-change-me"),
    )

    # Signed cookie session: not permanent — the session cookie is cleared when the user closes the
    # browser (standard "browser session"). Logout still clears the session immediately.
    # PERMANENT_SESSION_LIFETIME remains configured for API compatibility; it is unused unless
    # session.permanent is set to True elsewhere.
    _lifetime_h = int(os.environ.get("SESSION_LIFETIME_HOURS", "24"))
    _lifetime_h = max(1, min(_lifetime_h, 24 * 30))
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=_lifetime_h)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # Invalidate previous browser sessions on every server restart.
    app.config["SESSION_EPOCH"] = secrets.token_urlsafe(16)
    if os.environ.get("SESSION_COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes"):
        app.config["SESSION_COOKIE_SECURE"] = True

    using_injected_users_store = users_collection is not None
    if using_injected_users_store:
        app.config["SYNCIT_RELAX_AUTH"] = True
    if db_manager is not None:
        manager = db_manager
    elif using_injected_users_store:
        manager = InMemoryDbManager()
    else:
        manager = MongoConnectionManager()
    collection = users_collection
    # Unit tests inject FakeUsersCollection; skip Mongo-backed profiles, audit, and RBAC collection resolution.
    using_injected_users_store = users_collection is not None

    if collection is None:
        try:
            collection = manager.get_users_collection()
        except ConnectionError:
            collection = None

    learning_modules_coll = learning_modules_collection
    learning_q_coll = learning_questions_collection
    learning_att_coll = learning_question_attempts_collection
    learning_results_coll = learning_quiz_results_collection
    learning_progress_coll = learning_progress_collection
    learning_history_coll = learning_history_collection
    cicd_sim_coll = cicd_simulation_collection
    profiles_coll = user_profiles_collection
    audit_logs_coll = audit_logs_collection
    roles_coll = roles_collection

    def _ensure_profiles_audit():
        nonlocal profiles_coll, audit_logs_coll, roles_coll
        if using_injected_users_store:
            return
        if profiles_coll is not None and audit_logs_coll is not None and roles_coll is not None:
            return
        try:
            profiles_coll = manager.get_user_profiles_collection()
            audit_logs_coll = manager.get_audit_logs_collection()
            roles_coll = manager.get_roles_collection()
        except ConnectionError:
            pass

    def _client_ip() -> str:
        fwd = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        if fwd:
            return fwd[:256]
        return (request.remote_addr or "")[:256]

    def _session_audit_context() -> dict:
        _ensure_profiles_audit()
        return {
            "actor_email": (session.get("email") or "").strip().lower(),
            "actor_user_id": session.get("userId"),
            "ip_address": _client_ip(),
        }

    def _send_password_reset_email(to_email: str, reset_url: str) -> bool:
        return send_plain_email(
            to_email,
            "Reset your SyncIt password",
            "We received a request to reset your SyncIt password.\n\n"
            f"Use this link within 1 hour:\n{reset_url}\n\n"
            "If you did not request this, you can ignore this email.",
        )

    def _send_verification_code_email(to_email: str, code: str, *, purpose: str) -> bool:
        return send_verification_code_email(to_email, code, purpose=purpose)

    def _auth_requirements() -> dict[str, bool]:
        return {
            "require_gmail": gmail_required(app.config),
            "require_registration_verification": registration_verification_required(app.config),
        }

    def _establish_session(data: dict, remember_me: bool):
        remember_me = bool(remember_me)
        session.permanent = remember_me
        session["email"] = data["email"]
        session["userName"] = data.get("userName", "")
        session["role"] = data["role"]
        session["userId"] = data.get("id", "")
        session["session_epoch"] = app.config.get("SESSION_EPOCH")
        _ensure_profiles_audit()
        if audit_logs_coll is not None:
            append_audit_log(
                audit_logs_coll,
                action="session.login",
                resource_type="user",
                resource_id=data.get("id"),
                actor_user_id=data.get("id"),
                actor_email=data.get("email"),
                ip_address=_client_ip(),
            )
        _ensure_profiles_audit()
        user_theme = DEFAULT_THEME
        if profiles_coll is not None and data.get("id"):
            try:
                user_theme = get_user_theme(profiles_coll, ObjectId(data["id"]))
            except (InvalidId, TypeError):
                user_theme = DEFAULT_THEME
        session["theme"] = user_theme

        resp = make_response(
            jsonify(
                {
                    "email": data["email"],
                    "userName": data.get("userName", ""),
                    "role": data["role"],
                    "redirect": data["redirect"],
                    "id": data.get("id", ""),
                    "theme": user_theme,
                }
            ),
            200,
        )
        return _attach_theme_cookie(resp, user_theme)
    def _load_current_user_and_profile():
        cached = getattr(g, "_syncit_user_profile", None)
        if cached is not None:
            return cached
        active_collection, _ = _get_collection_or_error()
        if active_collection is None:
            return None, None
        email = _session_email()
        if not email:
            return None, None
        user = active_collection.find_one({"email": email})
        if not user:
            return None, None
        profile = None
        if profiles_coll is not None:
            try:
                profile = profiles_coll.find_one({"userId": user.get("_id")}) or None
            except Exception:
                profile = None
        g._syncit_user_profile = (user, profile)
        return g._syncit_user_profile

    def _dashboard_payload_from_session(*, enrich_profile: bool = False) -> dict | None:
        """Fast dashboard JSON from session; optional one DB round-trip for profile fields."""
        email = _session_email()
        if not email:
            return None
        user_name = (session.get("userName") or "").strip()
        role = normalize_role(session.get("role"), fallback=DEFAULT_REGISTRATION_ROLE)
        display_name = user_name or (email.split("@")[0] if "@" in email else email) or "User"
        profile = None
        if enrich_profile:
            _user, profile = _load_current_user_and_profile()
            if profile and profile.get("displayName"):
                display_name = str(profile.get("displayName") or "").strip() or display_name
        session_theme = normalize_theme(session.get("theme"))
        return {
            "welcomeText": f"Welcome back, {display_name}",
            "displayName": display_name,
            "email": email,
            "userName": user_name,
            "role": role,
            "profile": {
                "photoUrl": (profile or {}).get("photoUrl") if profile else None,
                "theme": theme_from_profile(profile)
                if profile
                else (session_theme or DEFAULT_THEME),
            },
            "modules": [],
        }

    def _filter_modules_for_student(user_doc: Any, modules: list) -> list:
        enrolled = student_enrolled_module_ids(user_doc)
        return [module for module in modules if (module.get("id") or "") in enrolled]

    def _build_available_courses_payload() -> dict | None:
        err = _resolve_learning_modules_collection()
        if err:
            return None
        courses = list_available_courses(learning_modules_coll)
        user_doc, _ = _load_current_user_and_profile()
        enrolled = student_enrolled_module_ids(user_doc)
        for course in courses:
            course_id = course.get("id") or ""
            status = (course.get("status") or "").lower()
            request_status = enrollment_request_status(user_doc, course_id)
            is_enrolled = course_id in enrolled
            course["enrolled"] = is_enrolled
            course["requestStatus"] = request_status
            course["canRequestEnroll"] = (
                status == "active"
                and not is_enrolled
                and request_status not in {"pending", "rejected"}
            )
            course["canEnroll"] = False
            course["href"] = (
                url_for("student_module_page", module_id=course_id)
                if status == "active" and is_enrolled
                else ""
            )
        return {"courses": courses}

    def _notify_students_about_catalog_course(module_payload: dict) -> None:
        active_collection, users_err = _get_collection_or_error()
        if users_err or not active_collection:
            return
        notify_students_new_course(
            active_collection,
            module_id=str(module_payload.get("id") or ""),
            title=str(module_payload.get("title") or ""),
            description=str(module_payload.get("description") or ""),
        )

    def _build_student_modules_payload() -> dict | None:
        err = _resolve_learning_modules_collection()
        if err:
            return None
        modules = list_published_modules(learning_modules_coll)
        for module in modules:
            module["href"] = (
                url_for("student_module_page", module_id=module["id"])
                if (module.get("status") or "").lower() != "soon"
                else "#"
            )
        _try_resolve_learning_progress_collection()
        user_doc, _ = _load_current_user_and_profile()
        modules = _filter_modules_for_student(user_doc, modules)
        if user_doc and user_doc.get("_id") is not None:
            attach_progress_status_to_modules(
                modules,
                learning_progress_coll,
                learning_modules_coll,
                user_id=user_doc["_id"],
            )
        else:
            for module in modules:
                st = (module.get("status") or "").lower()
                module["progressStatus"] = (
                    PROGRESS_STATUS_SOON if st == "soon" else PROGRESS_STATUS_NOT_STARTED
                )
        return {"learningModules": modules}

    def _build_student_home_payload() -> dict | None:
        email = _session_email()
        if not email:
            return None
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return None

        user_name = (session.get("userName") or "").strip()
        display_name = user_name or (email.split("@")[0] if "@" in email else email) or "User"
        user_doc, profile = _load_current_user_and_profile()
        if profile and profile.get("displayName"):
            display_name = str(profile.get("displayName") or "").strip() or display_name
        welcome_text = f"Welcome back, {display_name}"

        err = _resolve_learning_modules_collection()
        if err:
            return None
        learning_modules = list_published_modules(learning_modules_coll)
        for module in learning_modules:
            module["href"] = (
                url_for("student_module_page", module_id=module["id"])
                if (module.get("status") or "").lower() != "soon"
                else "#"
            )
        learning_modules = _filter_modules_for_student(user_doc, learning_modules)

        _try_resolve_learning_progress_collection()
        resume_payload: dict = {"available": False}
        progress_snapshot = {
            "overallProgressPercent": 0,
            "modulesStarted": 0,
            "lessonsCompleted": 0,
            "byModule": [],
        }
        if user_doc and learning_progress_coll is not None and user_doc.get("_id") is not None:
            practice_by_mid: dict[str, list[str]] = {}
            for m in learning_modules or []:
                mid_p = str(m.get("id") or "").strip()
                if mid_p:
                    practice_by_mid[mid_p] = _practice_ids_for_module(mid_p)
            snap = build_resume_snapshot(
                learning_progress_coll,
                learning_modules_coll,
                user_id=user_doc["_id"],
                practice_section_ids_by_module=practice_by_mid,
            )
            if snap.get("available"):
                resume_kwargs: dict[str, str] = {
                    "module_id": snap["moduleId"],
                    "section": snap["sectionId"],
                }
                phases = snap.get("phases") or {}
                mid_resume = snap["moduleId"]
                sid_resume = snap["sectionId"]
                if not phases.get("lessonsComplete"):
                    resume_href = url_for(
                        "student_module_lesson_page",
                        module_id=mid_resume,
                        section_id=sid_resume,
                    )
                elif not phases.get("practiceComplete"):
                    resume_href = url_for("student_module_practice_page", module_id=mid_resume)
                else:
                    resume_href = url_for(
                        "student_module_quiz_page", module_id=mid_resume, section=sid_resume
                    )
                resume_payload = {
                    "available": True,
                    "moduleId": mid_resume,
                    "sectionId": sid_resume,
                    "moduleTitle": snap["moduleTitle"],
                    "sectionTitle": snap["sectionTitle"],
                    "resumeHref": resume_href,
                }
            progress_snapshot = build_student_learning_progress_payload(
                learning_progress_coll,
                learning_modules_coll,
                user_id=user_doc["_id"],
            )
        elif user_doc and user_doc.get("_id") is not None:
            progress_snapshot = build_student_learning_progress_payload(
                None,
                learning_modules_coll,
                user_id=user_doc["_id"],
            )

        if user_doc and user_doc.get("_id") is not None:
            attach_progress_status_to_modules(
                learning_modules,
                learning_progress_coll,
                learning_modules_coll,
                user_id=user_doc["_id"],
            )
        else:
            for module in learning_modules:
                st = (module.get("status") or "").lower()
                module["progressStatus"] = (
                    PROGRESS_STATUS_SOON if st == "soon" else PROGRESS_STATUS_NOT_STARTED
                )

        recent_modules: list = []
        active_collection, _users_err = _get_collection_or_error()
        if active_collection is not None:
            recent_result = list_recent_modules(active_collection, user_email=email)
            if recent_result.get("ok"):
                recent_modules = (recent_result.get("data") or {}).get("recentModules") or []

        notifications = _enrich_student_notifications(list_student_notifications(user_doc))
        unread_notifications = sum(1 for note in notifications if not note.get("read"))

        history_rows: list = []
        _try_resolve_learning_history_collection()
        if learning_history_coll is not None and user_doc and user_doc.get("_id"):
            history_result = list_learning_history(
                learning_history_coll,
                user_id=user_doc["_id"],
                user_email=email,
                limit=LEARNING_HISTORY_DEFAULT_LIMIT,
            )
            if history_result.get("ok"):
                history_rows = (history_result.get("data") or {}).get("history") or []

        quiz_rows: list = []
        _try_resolve_learning_quiz_results_collection()
        if learning_results_coll is not None and email:
            quiz_result = list_quiz_results_for_user(
                learning_results_coll,
                user_email=email,
                limit=200,
            )
            if quiz_result.get("ok"):
                quiz_rows = (quiz_result.get("data") or {}).get("results") or []

        if user_doc and user_doc.get("_id"):
            attach_hours_to_progress(
                progress_snapshot,
                quiz_rows,
                history_collection=learning_history_coll,
                user_id=user_doc["_id"],
            )

        return {
            "welcomeText": welcome_text,
            "displayName": display_name,
            "profile": {
                "email": email,
                "userName": user_name,
                "role": role,
                "photoUrl": (profile or {}).get("photoUrl"),
                "theme": theme_from_profile(profile),
            },
            "stats": {
                "lessonsCompleted": progress_snapshot.get("lessonsCompleted") or 0,
                "modulesStarted": progress_snapshot.get("modulesStarted") or 0,
                "hoursTotal": progress_snapshot.get("hoursTotal") or 0,
                "streakDays": 0,
            },
            "progressPercent": progress_snapshot.get("overallProgressPercent") or 0,
            "progress": progress_snapshot,
            "history": history_rows,
            "learningModules": learning_modules,
            "recentModules": recent_modules,
            "resume": resume_payload,
            "notifications": notifications,
            "unreadNotifications": unread_notifications,
        }

    def _attach_theme_cookie(response, theme: str):
        value = normalize_theme(theme) or DEFAULT_THEME
        response.set_cookie(
            THEME_COOKIE,
            value,
            max_age=THEME_COOKIE_MAX_AGE,
            httponly=False,
            samesite="Lax",
        )
        return response

    def _attach_theme_cookie(response, theme: str):
        from app_core.theme_preference import normalize_theme

        value = normalize_theme(theme) or DEFAULT_THEME
        response.set_cookie(
            THEME_COOKIE,
            value,
            max_age=THEME_COOKIE_MAX_AGE,
            httponly=False,
            samesite="Lax",
        )
        return response

    def _normalize_photo_url(value: Any):
        raw = str(value or "").strip()
        if not raw:
            return None, None
        if len(raw) > 2048:
            return None, "photoUrl must be at most 2048 characters."
        parsed = urlparse(raw)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None, "photoUrl must be an absolute http/https URL."
        return raw, None

    def _normalize_display_name(value: Any):
        raw = str(value or "").strip()
        if not raw:
            return None, None
        if len(raw) > 200:
            return None, "displayName must be at most 200 characters."
        return raw, None

    def _profile_upload_dir() -> str:
        base_static = app.static_folder or os.path.join(app.root_path, "static")
        upload_dir = os.path.join(base_static, "uploads", "profile_photos")
        os.makedirs(upload_dir, exist_ok=True)
        return upload_dir

    def _save_profile_photo_file(user_id: Any, file_storage):
        if file_storage is None or not getattr(file_storage, "filename", ""):
            return None, "photo file is required."

        original = secure_filename(file_storage.filename or "")
        if not original:
            return None, "photo file name is invalid."
        ext = os.path.splitext(original)[1].lower()
        if ext not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
            return None, "photo must be one of: .jpg, .jpeg, .png, .gif, .webp"

        upload_dir = _profile_upload_dir()
        file_name = f"user_{str(user_id)}{ext}"
        full_path = os.path.join(upload_dir, file_name)
        file_storage.save(full_path)
        return f"/static/uploads/profile_photos/{file_name}", None

    def _resolve_learning_collections():
        nonlocal learning_q_coll, learning_results_coll
        if learning_q_coll is not None and learning_results_coll is not None:
            return None
        try:
            if learning_q_coll is None:
                learning_q_coll = manager.get_learning_questions_collection()
            if learning_results_coll is None:
                learning_results_coll = manager.get_learning_quiz_results_collection()
            return None
        except ConnectionError:
            return (jsonify({"error": "database connection unavailable."}), 503)

    def _try_resolve_learning_progress_collection():
        nonlocal learning_progress_coll
        if learning_progress_coll is not None:
            return
        if using_injected_users_store:
            return
        try:
            learning_progress_coll = manager.get_learning_progress_collection()
        except ConnectionError:
            pass

    def _try_resolve_learning_questions_collection():
        nonlocal learning_q_coll
        if learning_q_coll is not None:
            return
        if using_injected_users_store:
            return
        try:
            learning_q_coll = manager.get_learning_questions_collection()
        except ConnectionError:
            pass

    def _try_resolve_learning_quiz_results_collection():
        nonlocal learning_results_coll
        if learning_results_coll is not None:
            return
        if using_injected_users_store:
            return
        try:
            learning_results_coll = manager.get_learning_quiz_results_collection()
        except ConnectionError:
            pass

    def _try_resolve_learning_history_collection():
        nonlocal learning_history_coll
        if learning_history_coll is not None:
            return
        if using_injected_users_store:
            return
        try:
            learning_history_coll = manager.get_learning_history_collection()
        except ConnectionError:
            pass

    def _resolve_learning_modules_collection():
        nonlocal learning_modules_coll
        if learning_modules_coll is not None:
            return None
        try:
            learning_modules_coll = manager.get_learning_modules_collection()
            return None
        except ConnectionError:
            return (jsonify({"error": "database connection unavailable."}), 503)

    def _resolve_learning_questions_collections():
        return _resolve_learning_collections()

    def _get_collection_or_error():
        nonlocal collection
        if collection is not None:
            return collection, None
        try:
            collection = manager.get_users_collection()
            return collection, None
        except ConnectionError:
            return None, (jsonify({"error": "database connection unavailable."}), 503)

    def _resolve_roles_collection_optional():
        nonlocal roles_coll
        if using_injected_users_store:
            return None
        if roles_coll is not None:
            return roles_coll
        try:
            roles_coll = manager.get_roles_collection()
            return roles_coll
        except ConnectionError:
            return None

    def _current_role() -> str:
        email = _session_email()
        fallback_role = normalize_role(session.get("role"), fallback=DEFAULT_REGISTRATION_ROLE)
        if not email:
            return fallback_role
        if fallback_role in PRIVILEGED_ROLES:
            return fallback_role
        active_collection, _ = _get_collection_or_error()
        if active_collection is None:
            return fallback_role
        user = active_collection.find_one({"email": email})
        if user and user.get("role"):
            return normalize_role(user.get("role"), fallback=fallback_role)
        return fallback_role

    def _has_permission(permission_key: str) -> bool:
        role = _current_role()
        if permission_key in ROLE_FALLBACK_PERMISSIONS.get(role, set()):
            return True
        roles_collection = _resolve_roles_collection_optional()
        if roles_collection is None:
            return False
        role_doc = roles_collection.find_one({"roleKey": role}) or roles_collection.find_one(
            {"slug": role}
        )
        if not role_doc:
            return False
        keys = role_doc.get("permissionKeys") or []
        return permission_key in keys

    def _html_no_cache(template: str, **context):
        """Send HTML with cache disabled so template edits show up immediately."""
        response = make_response(render_template(template, **context))
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.context_processor
    def inject_syncit_nav():
        if not _session_email():
            return {"syncit_nav": None, "syncit_nav_body_class": ""}
        role = _current_role()
        profile_flag = (request.args.get("profile") or "").strip().lower() in (
            "1",
            "true",
            "yes",
        )
        active = resolve_active_nav(
            request.endpoint,
            role_key=role,
            profile_query=profile_flag,
        )
        is_staff = role in PRIVILEGED_ROLES
        nav = build_syncit_nav(
            role_key=role,
            active_nav=active,
            url_for=url_for,
            has_users_read=_has_permission("users.read") if is_staff else False,
        )
        body_class = (nav or {}).get("body_class", "") if nav else ""
        return {"syncit_nav": nav, "syncit_nav_body_class": body_class}

    def _redirect_to_login():
        return redirect(url_for("login_page"))

    def _password_reset_url(token: str) -> str:
        return url_for("reset_password_page", reset_token=token, _external=True)

    def _find_user_by_reset_token(active_collection: Any, token: str):
        if active_collection is None or not token:
            return None
        return active_collection.find_one({"resetPasswordToken": token})

    def _utc_expiry_is_valid(value: Any) -> bool:
        if value is None:
            return False
        if isinstance(value, datetime):
            expires_at = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
            return expires_at >= datetime.now(timezone.utc)
        return False

    @app.context_processor
    def inject_syncit_nav():
        email = (session.get("email") or "").strip()
        if not email:
            return {"syncit_nav": None, "syncit_nav_body_class": ""}
        role = _current_role()
        active_nav = resolve_active_nav(request.endpoint, role_key=role)
        nav = build_syncit_nav(role_key=role, active_nav=active_nav, url_for=url_for)
        return {
            "syncit_nav": nav,
            "syncit_nav_body_class": nav.get("body_class") or "",
        }

    def _session_email() -> str:
        email = (session.get("email") or "").strip()
        if not email:
            return ""
        if session.get("session_epoch") != app.config.get("SESSION_EPOCH"):
            session.clear()
            return ""
        return email

    def _privileged_session_error():
        if not _session_email():
            return jsonify({"error": "authentication required."}), 401
        if not _has_permission("dashboard.view_admin"):
            return jsonify({"error": "forbidden."}), 403
        return None

    def _learner_session_error():
        if not _session_email():
            return jsonify({"error": "authentication required."}), 401
        if _has_permission("dashboard.view_admin"):
            return jsonify({"error": "staff users do not use learner content APIs."}), 403
        return None

    def _cicd_simulation_session_error():
        """CI/CD simulation APIs are available to students and privileged staff."""
        if not _session_email():
            return jsonify({"error": "authentication required."}), 401
        return None

    def _try_resolve_cicd_simulation_collection():
        nonlocal cicd_sim_coll
        if cicd_sim_coll is not None:
            return
        try:
            cicd_sim_coll = manager.get_cicd_simulation_collection()
        except (AttributeError, ConnectionError):
            pass

    def _cicd_progress_for_session() -> dict:
        email = _session_email() or ""
        _try_resolve_cicd_simulation_collection()
        if cicd_sim_coll is not None and email:
            return get_cicd_simulation_progress(cicd_sim_coll, email)
        stored = session.get("cicd_simulation_progress")
        return normalize_progress(stored if isinstance(stored, dict) else None)

    def _save_cicd_progress(updates: dict) -> dict:
        email = _session_email() or ""
        _try_resolve_cicd_simulation_collection()
        if cicd_sim_coll is not None and email:
            return save_cicd_simulation_progress(cicd_sim_coll, email, updates)
        current = _cicd_progress_for_session()
        current.update({k: v for k, v in updates.items() if k in default_progress()})
        current["runUnlocked"] = bool(current.get("orderComplete"))
        session["cicd_simulation_progress"] = current
        return current

    def _cicd_content_payload() -> dict:
        _try_resolve_cicd_simulation_collection()
        return get_cicd_simulation_content(cicd_sim_coll)

    def _admin_session_error():
        if not _session_email():
            return jsonify({"error": "authentication required."}), 401
        if not _has_permission("dashboard.view_admin"):
            return jsonify({"error": "admin access required."}), 403
        return None

    def _list_catalog_modules_for_home() -> list[dict[str, Any]]:
        """Published catalog entries for the public home ticker (no login required)."""
        rows: list[dict[str, Any]] = []
        nonlocal learning_modules_coll
        try:
            if learning_modules_coll is None:
                learning_modules_coll = manager.get_learning_modules_collection()
            rows = list_published_modules(learning_modules_coll)
        except ConnectionError:
            rows = []
        if rows:
            return rows
        return [
            {
                "id": doc.get("moduleId", ""),
                "title": doc.get("title", ""),
                "description": doc.get("description", ""),
                "status": doc.get("status", "active"),
            }
            for doc in BUILTIN_LEARNING_MODULES
            if (doc.get("status") or "").lower() in {"active", "soon"}
        ]

    def _build_home_landing_context() -> dict[str, Any]:
        ticker_items: list[dict[str, str]] = []
        active_count = 0
        for module in _list_catalog_modules_for_home():
            title = str(module.get("title") or "").strip()
            if not title:
                continue
            status = (module.get("status") or "").lower()
            if status == "soon":
                ticker_items.append({"kind": "soon", "text": f"Coming soon: {title}"})
            else:
                active_count += 1
                ticker_items.append({"kind": "live", "text": f"Now available: {title}"})
        if not ticker_items:
            ticker_items = [
                {
                    "kind": "live",
                    "text": "Start learning Git, CI/CD, and deployment workflows on SyncIt",
                }
            ]
        dashboard_href: str | None = None
        if _session_email():
            dashboard_href = (
                url_for("dashboard_admin")
                if _current_role() in PRIVILEGED_ROLES
                else url_for("dashboard_student")
            )
        return {
            "home_ticker_items": ticker_items,
            "home_ticker_items_loop": ticker_items + ticker_items,
            "home_active_module_count": active_count,
            "home_dashboard_href": dashboard_href,
        }

    @app.route("/", methods=["GET"])
    def index():
        return _html_no_cache("home.html", **_build_home_landing_context())

    def _register_form():
        return _html_no_cache("register.html")

    app.add_url_rule("/join", view_func=_register_form, methods=["GET"], endpoint="join_page")
    app.add_url_rule("/register", view_func=_register_form, methods=["GET"], endpoint="register_page")
    app.add_url_rule("/signup", view_func=_register_form, methods=["GET"], endpoint="signup_page")

    @app.route("/login", methods=["GET"])
    def login_page():
        return _html_no_cache("login.html")

    @app.route("/forgot-password", methods=["GET"])
    def forgot_password_page():
        return _html_no_cache("forgot_password.html")

    @app.route("/reset-password/<reset_token>", methods=["GET"])
    def reset_password_page(reset_token: str):
        return _html_no_cache("reset_password.html", reset_token=reset_token)

    @app.route("/welcome", methods=["GET"])
    def welcome_page():
        return _html_no_cache("welcome.html")

    @app.route("/dashboard/student", methods=["GET"])
    def dashboard_student():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))
        student_home_bootstrap = _build_student_home_payload()
        dash_bootstrap = student_home_bootstrap or _dashboard_payload_from_session()
        return _html_no_cache(
            "dashboard_student.html",
            dash_bootstrap=dash_bootstrap,
            student_home_bootstrap=student_home_bootstrap,
        )

    @app.route("/dashboard/lecturer", methods=["GET"])
    def dashboard_lecturer():
        """Legacy URL; lecturers use the admin dashboard."""
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_student"))
        return redirect(url_for("dashboard_admin"))

    @app.route("/dashboard/admin", methods=["GET"])
    def dashboard_admin():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_student"))
        bootstrap = _dashboard_payload_from_session(enrich_profile=True)
        response = make_response(
            render_template(
                "dashboard_admin.html",
                module_titles=LEARNING_MODULE_TITLES,
                dash_bootstrap=bootstrap,
            )
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/learning-modules", methods=["GET"])
    def student_learning_modules_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("admin_learning_modules_page"))
        modules_bootstrap = _build_student_modules_payload()
        return _html_no_cache(
            "student_learning_modules.html",
            modules_bootstrap=modules_bootstrap,
        )

    @app.route("/available-courses", methods=["GET"])
    def student_available_courses_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("admin_learning_modules_page"))
        courses_bootstrap = _build_available_courses_payload()
        return _html_no_cache(
            "student_available_courses.html",
            courses_bootstrap=courses_bootstrap,
        )

    def _student_settings_page_response():
        profile_bootstrap = _dashboard_payload_from_session(enrich_profile=True)
        return _html_no_cache(
            "student_settings.html",
            profile_bootstrap=profile_bootstrap,
        )

    @app.route("/settings", methods=["GET"])
    def student_settings_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))
        return _student_settings_page_response()

    @app.route("/profile", methods=["GET"])
    def student_profile_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))
        return redirect(url_for("student_settings_page"))

    @app.route("/admin/learning-modules", methods=["GET"])
    def admin_learning_modules_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("student_learning_modules_page"))
        return _html_no_cache("admin_learning_modules.html")

    @app.route("/admin/learning-modules/new", methods=["GET"])
    def admin_learning_module_new_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("student_learning_modules_page"))
        return _html_no_cache("admin_learning_module_new.html")

    @app.route("/admin/learning-modules/<module_id>/edit", methods=["GET"])
    def admin_learning_module_edit_page(module_id: str):
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("student_learning_modules_page"))
        err = _resolve_learning_modules_collection()
        if err:
            return err
        modules = list_all_modules_for_admin(learning_modules_coll)
        module = next((row for row in modules if row.get("id") == module_id), None)
        if not module:
            return _html_no_cache("admin_learning_modules.html"), 404
        return _html_no_cache("admin_learning_module_edit.html", module=module)

    @app.route("/admin/users", methods=["GET"])
    def admin_users_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_student"))
        response = make_response(
            render_template("admin_users.html", module_titles=LEARNING_MODULE_TITLES)
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/admin/student-analytics", methods=["GET"])
    def admin_student_analytics_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_student"))
        response = make_response(
            render_template(
                "admin_student_analytics.html",
                module_titles=LEARNING_MODULE_TITLES,
            )
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/admin/cicd-simulation", methods=["GET"])
    def admin_cicd_simulation_page():
        """Render the CI/CD pipeline simulation for admins (student lab preview)."""
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role not in PRIVILEGED_ROLES:
            return redirect(url_for("cicd_simulation_page"))
        return _html_no_cache("admin_cicd_simulation.html")

    def _practice_ids_for_module(mid: str) -> list[str]:
        _err = _resolve_learning_questions_collections()
        if _err or learning_q_coll is None:
            return []
        return practice_section_ids_for_module(learning_q_coll, mid)

    def _module_progress_doc(user: Any, mid: str) -> dict | None:
        _try_resolve_learning_progress_collection()
        if learning_progress_coll is None or not user or not user.get("_id"):
            return None
        row = learning_progress_coll.find_one({"userId": user["_id"], "moduleId": (mid or "").strip()})
        return row if isinstance(row, dict) else None

    def _module_phase_gate(module: dict, user: Any, mid: str) -> dict:
        return build_module_phase_progress(
            module,
            _module_progress_doc(user, mid),
            practice_section_ids=_practice_ids_for_module(mid),
        )

    def _student_module_common(module_id: str):
        if not _session_email():
            return None, None, _redirect_to_login()
        if _current_role() in PRIVILEGED_ROLES:
            return None, None, redirect(url_for("dashboard_admin"))
        err = _resolve_learning_modules_collection()
        if err:
            return None, None, err
        module = get_published_module(learning_modules_coll, module_id)
        if not module:
            return None, None, _html_no_cache("dashboard_student.html")
        user, _profile = _load_current_user_and_profile()
        if user and not is_student_enrolled_in_module(user, str(module.get("id") or module_id)):
            return None, None, redirect(url_for("student_available_courses_page"))
        return module, user, None

    def _record_module_visit(module: dict, *, href: str) -> None:
        try:
            active_users_collection, _ = _get_collection_or_error()
            if active_users_collection is not None:
                record_recent_module_access(
                    active_users_collection,
                    user_email=_session_email(),
                    module_id=module["id"],
                    module_title=module["title"],
                    module_href=href,
                )
        except Exception:
            logger.warning("Could not store recent module access for %s", module.get("id"), exc_info=True)
        try:
            _try_resolve_learning_history_collection()
            active_user, _ = _load_current_user_and_profile()
            if learning_history_coll is not None and active_user and active_user.get("_id"):
                log_module_opened(
                    learning_history_coll,
                    user_id=active_user["_id"],
                    user_email=_session_email(),
                    module_id=module["id"],
                    module_title=module.get("title") or module["id"],
                )
        except Exception:
            logger.warning("Could not log learning history for module %s", module.get("id"), exc_info=True)

    def _lessons_phase_url(module: dict, user: Any, mid: str) -> str:
        entry = lessons_phase_entry(module, _module_progress_doc(user, mid))
        sid = str(entry.get("section_id") or "").strip()
        if not sid:
            return url_for("student_module_page", module_id=mid)
        if entry.get("review"):
            return url_for(
                "student_module_lesson_page",
                module_id=mid,
                section_id=sid,
                review="1",
            )
        return url_for("student_module_lesson_page", module_id=mid, section_id=sid)

    def _module_page_response(
        template: str, module: dict, module_id: str, *, user: Any = None, **extra
    ):
        _ph = "0" * 24
        _detail_url = url_for("student_quiz_result_page", submission_id=_ph)
        quiz_result_url_prefix = _detail_url[: -len(_ph)] if len(_detail_url) >= len(_ph) else _detail_url
        mid = str(module.get("id") or module_id)
        phases = _module_phase_gate(module, user, mid) if user else {}
        ctx = dict(
            module_title=module["title"],
            module_description=module["description"],
            module_id=mid,
            module_sections=module["sections"],
            module_details_api_url=url_for("api_student_module_details", module_id=mid),
            questions_api_url=url_for("api_student_module_questions", module_id=mid),
            answers_api_url=url_for("api_student_module_answers", module_id=mid),
            quiz_result_url_prefix=quiz_result_url_prefix,
            progress_save_url=url_for("api_student_learning_progress"),
            lessons_url=(
                _lessons_phase_url(module, user, mid)
                if user
                else url_for("student_module_page", module_id=mid)
            ),
            practice_url=url_for("student_module_practice_page", module_id=mid),
            quiz_url=url_for("student_module_quiz_page", module_id=mid),
            phases_lessons_complete=phases.get("lessonsComplete", False),
            phases_practice_complete=phases.get("practiceComplete", False),
        )
        ctx.update(extra)
        response = make_response(render_template(template, **ctx))
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/learn/<module_id>", methods=["GET"])
    def student_module_page(module_id: str):
        """Entry: send learners to the current lesson page (or practice when done)."""
        module, user, early = _student_module_common(module_id)
        if early:
            return early

        step = (request.args.get("step") or "").strip().lower()
        if step == "practice":
            return redirect(url_for("student_module_practice_page", module_id=module_id))
        if step == "quiz":
            return redirect(url_for("student_module_quiz_page", module_id=module_id))

        review = (request.args.get("review") or "").strip().lower() in ("1", "true", "yes")
        mid = str(module.get("id") or module_id)
        phases = _module_phase_gate(module, user, mid)
        if phases.get("lessonsComplete") and not review:
            return redirect(url_for("student_module_practice_page", module_id=mid))

        progress_doc = _module_progress_doc(user, mid)
        section_id = (request.args.get("section") or "").strip()
        if not section_id:
            section_id = first_incomplete_lesson_section_id(module, progress_doc)
        if not section_id:
            return redirect(url_for("student_module_practice_page", module_id=mid))
        return redirect(
            url_for(
                "student_module_lesson_page",
                module_id=mid,
                section_id=section_id,
                **({"review": "1"} if review else {}),
            )
        )

    @app.route("/learn/<module_id>/lesson/<section_id>", methods=["GET"])
    def student_module_lesson_page(module_id: str, section_id: str):
        """One lesson per page — full-width reading view."""
        module, user, early = _student_module_common(module_id)
        if early:
            return early

        review = (request.args.get("review") or "").strip().lower() in ("1", "true", "yes")
        mid = str(module.get("id") or module_id)
        phases = _module_phase_gate(module, user, mid)
        if phases.get("lessonsComplete") and not review:
            return redirect(url_for("student_module_practice_page", module_id=mid))

        progress_doc = _module_progress_doc(user, mid)
        lesson = lesson_page_context(module, progress_doc, section_id)
        if not lesson:
            fallback = first_incomplete_lesson_section_id(module, progress_doc)
            if fallback and fallback != section_id:
                return redirect(
                    url_for(
                        "student_module_lesson_page",
                        module_id=mid,
                        section_id=fallback,
                        **({"review": "1"} if review else {}),
                    )
                )
            return redirect(
                url_for(
                    "student_module_page",
                    module_id=mid,
                    **({"review": "1"} if review else {}),
                )
            )

        _try_resolve_learning_progress_collection()
        if learning_progress_coll is not None and learning_modules_coll is not None and user and user.get("_id"):
            upsert_student_section_progress(
                learning_progress_coll,
                learning_modules_coll,
                user_id=user["_id"],
                module_id=mid,
                section_id=lesson["section_id"],
            )

        _record_module_visit(
            module,
            href=url_for(
                "student_module_lesson_page",
                module_id=mid,
                section_id=lesson["section_id"],
            ),
        )

        prev_href = None
        if lesson.get("prev_section_id"):
            prev_href = url_for(
                "student_module_lesson_page",
                module_id=mid,
                section_id=lesson["prev_section_id"],
                **({"review": "1"} if review else {}),
            )
        next_href = None
        if lesson.get("next_section_id"):
            next_href = url_for(
                "student_module_lesson_page",
                module_id=mid,
                section_id=lesson["next_section_id"],
                **({"review": "1"} if review else {}),
            )

        pct = int(100 * lesson["done_count"] / lesson["total"]) if lesson["total"] else 0
        return _module_page_response(
            "module_lesson.html",
            module,
            module_id,
            user=user,
            module_phase="lessons",
            lesson=lesson,
            lesson_progress_percent=pct,
            prev_href=prev_href,
            next_href=next_href,
            review_mode=review,
            complete_url=url_for(
                "student_module_lesson_complete",
                module_id=mid,
                section_id=lesson["section_id"],
            ),
        )

    @app.route("/learn/<module_id>/lesson/<section_id>/complete", methods=["POST"])
    def student_module_lesson_complete(module_id: str, section_id: str):
        """Mark lesson read and go to the next lesson or practice."""
        if not _session_email():
            return _redirect_to_login()
        if _current_role() in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))

        module, user, early = _student_module_common(module_id)
        if early:
            return early

        mid = str(module.get("id") or module_id)
        sid = (section_id or "").strip()
        _try_resolve_learning_progress_collection()
        if learning_progress_coll is None or learning_modules_coll is None or not user or not user.get("_id"):
            return redirect(url_for("student_module_lesson_page", module_id=mid, section_id=sid))

        result = mark_student_lesson_completed(
            learning_progress_coll,
            learning_modules_coll,
            user_id=user["_id"],
            module_id=mid,
            section_id=sid,
        )
        if not result.get("ok"):
            return redirect(url_for("student_module_lesson_page", module_id=mid, section_id=sid))

        progress_doc = learning_progress_coll.find_one({"userId": user["_id"], "moduleId": mid})
        phases = _module_phase_gate(module, user, mid)
        if phases.get("lessonsComplete"):
            return redirect(url_for("student_module_practice_page", module_id=mid))

        lesson = lesson_page_context(module, progress_doc, sid)
        next_sid = (lesson or {}).get("next_section_id")
        if next_sid:
            return redirect(
                url_for("student_module_lesson_page", module_id=mid, section_id=next_sid)
            )
        return redirect(url_for("student_module_practice_page", module_id=mid))

    @app.route("/learn/<module_id>/practice", methods=["GET"])
    def student_module_practice_page(module_id: str):
        """Practice questions after all lessons are complete."""
        module, user, early = _student_module_common(module_id)
        if early:
            return early
        mid = str(module.get("id") or module_id)
        phases = _module_phase_gate(module, user, mid)
        if not phases.get("lessonsComplete"):
            return redirect(url_for("student_module_page", module_id=module_id))
        review = (request.args.get("review") or "").strip().lower() in ("1", "true", "yes")
        if phases.get("practiceComplete") and not review:
            return redirect(url_for("student_module_quiz_page", module_id=mid))
        _record_module_visit(
            module, href=url_for("student_module_practice_page", module_id=module["id"])
        )
        return _module_page_response(
            "module_practice.html",
            module,
            module_id,
            user=user,
            module_phase="practice",
        )

    @app.route("/learn/<module_id>/quiz", methods=["GET"])
    def student_module_quiz_page(module_id: str):
        """Lesson quizzes after all practice is complete."""
        module, user, early = _student_module_common(module_id)
        if early:
            return early
        mid = str(module.get("id") or module_id)
        phases = _module_phase_gate(module, user, mid)
        if not phases.get("lessonsComplete"):
            return redirect(url_for("student_module_page", module_id=mid))
        if not phases.get("practiceComplete"):
            return redirect(url_for("student_module_practice_page", module_id=mid))
        initial_section_id = (request.args.get("section") or "").strip()
        _record_module_visit(module, href=url_for("student_module_quiz_page", module_id=mid))
        return _module_page_response(
            "module_quiz.html",
            module,
            module_id,
            user=user,
            initial_section_id=initial_section_id,
            module_phase="quiz",
        )

    @app.route("/quiz-results", methods=["GET"])
    def student_quiz_results_list_page():
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))
        _ph = "0" * 24
        _detail_full = url_for("student_quiz_result_page", submission_id=_ph)
        quiz_detail_url_prefix = _detail_full[: -len(_ph)] if len(_detail_full) >= len(_ph) else _detail_full
        response = make_response(
            render_template(
                "quiz_results.html",
                module_titles=LEARNING_MODULE_TITLES,
                quiz_results_api_url=url_for("api_student_quiz_results_list"),
                dashboard_url=url_for("dashboard_student"),
                quiz_detail_url_prefix=quiz_detail_url_prefix,
            )
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/quiz-results/<submission_id>", methods=["GET"])
    def student_quiz_result_page(submission_id: str):
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))
        response = make_response(
            render_template(
                "quiz_result.html",
                submission_id=submission_id,
                module_titles=LEARNING_MODULE_TITLES,
                detail_api_url=url_for("api_student_quiz_result_detail", submission_id=submission_id),
                questions_url_template=url_for(
                    "api_student_module_questions", module_id="__MODULE_ID__"
                ),
                learn_url_template=url_for("student_module_page", module_id="__MODULE_ID__"),
                quiz_results_list_url=url_for("student_quiz_results_list_page"),
                dashboard_url=url_for("dashboard_student"),
            )
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/api/student/modules", methods=["GET"])
    def api_student_modules():
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_modules_collection()
        if err:
            return err
        modules = list_published_modules(learning_modules_coll)
        for module in modules:
            module["href"] = (
                url_for("student_module_page", module_id=module["id"])
                if (module.get("status") or "").lower() != "soon"
                else "#"
            )
        _try_resolve_learning_progress_collection()
        user_doc, _ = _load_current_user_and_profile()
        modules = _filter_modules_for_student(user_doc, modules)
        if user_doc and user_doc.get("_id") is not None:
            attach_progress_status_to_modules(
                modules,
                learning_progress_coll,
                learning_modules_coll,
                user_id=user_doc["_id"],
            )
        else:
            for module in modules:
                st = (module.get("status") or "").lower()
                module["progressStatus"] = (
                    PROGRESS_STATUS_SOON if st == "soon" else PROGRESS_STATUS_NOT_STARTED
                )
        return jsonify({"learningModules": modules}), 200

    @app.route("/api/student/available-courses", methods=["GET"])
    def api_student_available_courses():
        denied = _learner_session_error()
        if denied:
            return denied
        payload = _build_available_courses_payload()
        if payload is None:
            return jsonify({"error": "could not load available courses."}), 503
        return jsonify(payload), 200

    @app.route("/api/student/enrollments", methods=["POST"])
    def api_student_enrollments():
        denied = _learner_session_error()
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        module_id = str(body.get("moduleId") or "").strip()
        if not module_id:
            return jsonify({"error": "moduleId is required."}), 400
        err = _resolve_learning_modules_collection()
        if err:
            return err
        if not get_enrollable_module(learning_modules_coll, module_id):
            return jsonify({"error": "course not found or not open for enrollment."}), 404
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        result = request_course_enrollment(
            active_collection,
            user_email=_session_email(),
            module_id=module_id,
        )
        if not result.get("ok"):
            return jsonify({"error": result.get("error") or "enrollment request failed."}), result.get("status", 400)
        data = result.get("data") or {}
        if data.get("requestStatus") == "approved" or data.get("alreadyEnrolled"):
            data["href"] = url_for("student_module_page", module_id=module_id)
        return jsonify(data), result.get("status", 200)

    def _enrich_student_notifications(notifications: list) -> list:
        enriched = []
        for note in notifications or []:
            row = dict(note)
            hint = notification_link_hint(row)
            if hint == NOTIFICATION_LINK_AVAILABLE_COURSES:
                row["href"] = url_for("student_available_courses_page")
            elif hint == NOTIFICATION_LINK_LEARN_MODULE:
                row["href"] = url_for("student_module_page", module_id=row.get("moduleId") or "")
            else:
                row["href"] = url_for("student_learning_modules_page")
            enriched.append(row)
        return enriched

    @app.route("/api/student/notifications", methods=["GET"])
    def api_student_notifications():
        denied = _learner_session_error()
        if denied:
            return denied
        user_doc, _ = _load_current_user_and_profile()
        notifications = _enrich_student_notifications(list_student_notifications(user_doc))
        unread = sum(1 for note in notifications if not note.get("read"))
        return jsonify({"notifications": notifications, "unreadCount": unread}), 200

    @app.route("/api/student/notifications/read-all", methods=["POST"])
    def api_student_notifications_read_all():
        denied = _learner_session_error()
        if denied:
            return denied
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        result = mark_all_notifications_read(
            active_collection,
            user_email=_session_email(),
        )
        if not result.get("ok"):
            return (
                jsonify({"error": result.get("error") or "could not update notifications."}),
                result.get("status", 400),
            )
        return jsonify(result.get("data") or {}), result.get("status", 200)

    @app.route("/api/student/notifications/<notification_id>/read", methods=["POST"])
    def api_student_notification_read(notification_id: str):
        denied = _learner_session_error()
        if denied:
            return denied
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        result = mark_notification_read(
            active_collection,
            user_email=_session_email(),
            notification_id=notification_id,
        )
        if not result.get("ok"):
            return jsonify({"error": result.get("error") or "could not update notification."}), result.get("status", 400)
        return jsonify(result.get("data") or {}), result.get("status", 200)

    @app.route("/api/student/modules/<module_id>", methods=["GET"])
    def api_student_module_details(module_id: str):
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_modules_collection()
        if err:
            return err
        module = get_published_module(learning_modules_coll, module_id)
        if not module:
            return jsonify({"error": "module not found."}), 404
        mid = (module_id or "").strip()
        _try_resolve_learning_progress_collection()
        active_user, _p = _load_current_user_and_profile()
        row = None
        if (
            active_user
            and learning_progress_coll is not None
            and active_user.get("_id") is not None
        ):
            row = learning_progress_coll.find_one(
                {"userId": active_user["_id"], "moduleId": mid}
            )
        practice_ids = _practice_ids_for_module(mid)
        phases = build_module_phase_progress(module, row, practice_section_ids=practice_ids)
        progress_payload: dict = {
            "sectionIdsSeen": list((row or {}).get("sectionIdsSeen") or []),
            "sectionIdsLessonsCompleted": phases.get("sectionIdsLessonsCompleted") or [],
            "sectionIdsPracticeCompleted": phases.get("sectionIdsPracticeCompleted") or [],
            "sectionIdsCompleted": phases.get("sectionIdsCompleted") or [],
            "lastSectionId": (row or {}).get("lastSectionId"),
            "phases": {
                "lessonsComplete": phases.get("lessonsComplete"),
                "practiceComplete": phases.get("practiceComplete"),
                "quizComplete": phases.get("quizComplete"),
            },
            "practiceRequiredSectionIds": practice_ids,
        }
        payload = dict(module)
        payload["progress"] = progress_payload
        return jsonify(payload), 200

    @app.route("/api/student/recent-modules", methods=["GET"])
    def api_student_recent_modules():
        denied = _learner_session_error()
        if denied:
            return denied
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        result = list_recent_modules(active_collection, user_email=_session_email())
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/api/student/learning-history", methods=["GET"])
    def api_student_learning_history():
        """Return signed-in student's learning activity history (newest first)."""
        denied = _learner_session_error()
        if denied:
            return denied
        _try_resolve_learning_history_collection()
        if learning_history_coll is None:
            return jsonify({"error": "learning history unavailable."}), 503
        active_user, _ = _load_current_user_and_profile()
        if not active_user or not active_user.get("_id"):
            return jsonify({"error": "user not found."}), 404
        limit_raw = request.args.get("limit")
        try:
            limit = int(limit_raw) if limit_raw is not None else LEARNING_HISTORY_DEFAULT_LIMIT
        except (TypeError, ValueError):
            return jsonify({"error": "limit must be a positive integer."}), 400
        result = list_learning_history(
            learning_history_coll,
            user_id=active_user["_id"],
            user_email=_session_email(),
            limit=limit,
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/cicd-simulation", methods=["GET"])
    def cicd_simulation_page():
        """Render the CI/CD pipeline simulation page for enrolled students."""
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))
        return _html_no_cache("cicd_simulation.html")

    @app.route("/api/student/cicd-simulation/run", methods=["GET"])
    def api_cicd_simulation_run():
        """SSE endpoint — stream a simulated CI/CD pipeline run."""
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        role = _current_role()
        if role not in PRIVILEGED_ROLES and not _cicd_progress_for_session().get("orderComplete"):
            return jsonify({"error": "complete the ordering exercise before running the pipeline."}), 403
        fail_stage = (request.args.get("fail") or "").strip() or None
        speed_raw = request.args.get("speed", "1")
        try:
            speed = float(speed_raw)
        except (TypeError, ValueError):
            speed = 1.0

        return Response(
            stream_with_context(run_pipeline_simulation(fail_stage=fail_stage, speed=speed)),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @app.route("/api/student/cicd-simulation/summary", methods=["GET"])
    def api_cicd_simulation_summary():
        """Return pipeline stage metadata (no execution)."""
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        return jsonify(get_simulation_summary())

    @app.route("/api/student/cicd-simulation/content", methods=["GET"])
    def api_cicd_simulation_content():
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        content = _cicd_content_payload()
        summary = get_simulation_summary()
        return jsonify(
            {
                "content": content,
                "pipelineStages": summary.get("stages") or [],
                "stageOrder": summary.get("stageOrder") or [],
            }
        )

    @app.route("/api/student/cicd-simulation/progress", methods=["GET"])
    def api_cicd_simulation_progress_get():
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        return jsonify(_cicd_progress_for_session())

    @app.route("/api/student/cicd-simulation/progress", methods=["PATCH"])
    def api_cicd_simulation_progress_patch():
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        payload = request.get_json(silent=True) or {}
        allowed = {}
        if "learnCardIndex" in payload:
            try:
                allowed["learnCardIndex"] = max(0, int(payload.get("learnCardIndex")))
            except (TypeError, ValueError):
                pass
        if payload.get("learnComplete") is True:
            allowed["learnComplete"] = True
            allowed["learnCardIndex"] = max(
                allowed.get("learnCardIndex", 0),
                len((_cicd_content_payload().get("learnCards") or [])),
            )
        return jsonify(_save_cicd_progress(allowed))

    @app.route("/api/student/cicd-simulation/quiz-submit", methods=["POST"])
    def api_cicd_simulation_quiz_submit():
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        if not _cicd_progress_for_session().get("learnComplete"):
            return jsonify({"error": "complete the learning section first."}), 403
        payload = request.get_json(silent=True) or {}
        answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
        content = _cicd_content_payload()
        result = validate_quiz_submission(content, answers)
        attempt = build_quiz_attempt_snapshot(result)
        progress_updates: dict[str, Any] = {"quizLastAttempt": attempt}
        if result.get("passed"):
            progress_updates["quizComplete"] = True
            progress_updates["quizBestScore"] = max(
                int(_cicd_progress_for_session().get("quizBestScore") or 0),
                int(result.get("correct") or 0),
            )
        saved = _save_cicd_progress(progress_updates)
        result["lastAttempt"] = saved.get("quizLastAttempt") or attempt
        return jsonify(result)

    @app.route("/api/student/cicd-simulation/order-check", methods=["POST"])
    def api_cicd_simulation_order_check():
        denied = _cicd_simulation_session_error()
        if denied:
            return denied
        if not _cicd_progress_for_session().get("quizComplete"):
            return jsonify({"error": "pass the quiz before ordering stages."}), 403
        payload = request.get_json(silent=True) or {}
        order = payload.get("order") if isinstance(payload.get("order"), list) else []
        content = _cicd_content_payload()
        result = validate_stage_order(content, order)
        if result.get("correct"):
            _save_cicd_progress({"orderComplete": True})
            result["runUnlocked"] = True
        return jsonify(result)

    @app.route("/api/admin/cicd-simulation/content", methods=["GET", "PUT"])
    def api_admin_cicd_simulation_content():
        denied = _admin_session_error()
        if denied:
            return denied
        _try_resolve_cicd_simulation_collection()
        if request.method == "GET":
            return jsonify(_cicd_content_payload())
        if cicd_sim_coll is None:
            return jsonify({"error": "content storage unavailable."}), 503
        payload = request.get_json(silent=True) or {}
        saved = save_cicd_simulation_content(cicd_sim_coll, payload)
        return jsonify(saved)

    @app.route("/admin/cicd-simulation/content", methods=["GET"])
    def admin_cicd_simulation_content_page():
        if not _session_email():
            return _redirect_to_login()
        if _current_role() not in PRIVILEGED_ROLES:
            return redirect(url_for("cicd_simulation_page"))
        return _html_no_cache("admin_cicd_simulation_content.html")

    @app.route("/api/student/ai-chat", methods=["POST"])
    def api_student_ai_chat():
        """Return an AI assistant response to the student's message."""
        denied = _learner_session_error()
        if denied:
            return denied
        payload = request.get_json(silent=True) or {}
        message = (payload.get("message") or "").strip()
        if not message:
            return jsonify({"error": "message is required."}), 400
        history = payload.get("history") or []
        result = get_chat_response(message, history=history)
        return jsonify(result)

    @app.route("/api/admin/modules", methods=["GET", "POST"])
    def api_admin_modules():
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.read"):
            return jsonify({"error": "forbidden."}), 403
        err = _resolve_learning_modules_collection()
        if err:
            return err
        if request.method == "POST":
            if not _has_permission("users.write"):
                return jsonify({"error": "forbidden."}), 403
            payload = request.get_json(silent=True) or {}
            result = create_module_content(
                learning_modules_coll,
                payload=payload,
                actor_email=_session_email(),
            )
            if not result["ok"]:
                return jsonify({"error": result["error"]}), result["status"]
            logger.info(
                "AUDIT module_create actor=%s module_id=%s",
                session.get("email"),
                payload.get("moduleId"),
            )
            module_data = result["data"]
            if should_notify_catalog_course(
                previous_status=None,
                next_status=str(module_data.get("status") or ""),
            ):
                _notify_students_about_catalog_course(module_data)
            return jsonify(module_data), result["status"]
        modules = list_all_modules_for_admin(learning_modules_coll)
        return jsonify({"modules": modules}), 200

    @app.route("/api/admin/modules/<module_id>", methods=["PUT"])
    def api_admin_update_module(module_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.write"):
            return jsonify({"error": "forbidden."}), 403
        err = _resolve_learning_modules_collection()
        if err:
            return err
        existing = learning_modules_coll.find_one({"moduleId": (module_id or "").strip()})
        previous_status = (existing or {}).get("status")
        payload = request.get_json(silent=True) or {}
        result = update_module_content(
            learning_modules_coll,
            module_id=module_id,
            payload=payload,
            actor_email=_session_email(),
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        logger.info("AUDIT module_update actor=%s module_id=%s", session.get("email"), module_id)
        module_data = result["data"]
        if should_notify_catalog_course(
            previous_status=str(previous_status or ""),
            next_status=str(module_data.get("status") or ""),
        ):
            _notify_students_about_catalog_course(module_data)
        return jsonify(module_data), result["status"]

    @app.route("/api/admin/modules/<module_id>/questions", methods=["GET", "PUT"])
    def api_admin_module_questions(module_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        if request.method == "GET":
            if not _has_permission("users.read"):
                return jsonify({"error": "forbidden."}), 403
        elif not _has_permission("users.write"):
            return jsonify({"error": "forbidden."}), 403
        err = _resolve_learning_questions_collections()
        if err:
            return err
        err = _resolve_learning_modules_collection()
        if err:
            return err
        mid = (module_id or "").strip()
        module_doc = learning_modules_coll.find_one({"moduleId": mid})
        if not module_doc:
            return jsonify({"error": "module not found."}), 404
        if request.method == "GET":
            result = list_questions_for_admin(learning_q_coll, mid)
            if not result["ok"]:
                return jsonify({"error": result["error"]}), result["status"]
            return jsonify(result["data"]), result["status"]
        payload = request.get_json(silent=True) or {}
        section_ids = [
            str(section.get("sectionId") or "").strip()
            for section in (module_doc.get("sections") or [])
            if isinstance(section, dict) and (section.get("sectionId") or "").strip()
        ]
        result = replace_questions_for_module(
            learning_q_coll,
            mid,
            payload,
            valid_section_ids=section_ids,
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        logger.info("AUDIT module_questions_update actor=%s module_id=%s", session.get("email"), mid)
        return jsonify(result["data"]), result["status"]

    @app.route("/api/admin/modules/<module_id>", methods=["DELETE"])
    def api_admin_delete_module(module_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.write"):
            return jsonify({"error": "forbidden."}), 403
        err = _resolve_learning_modules_collection()
        if err:
            return err
        _try_resolve_learning_questions_collection()
        _try_resolve_learning_progress_collection()
        _try_resolve_learning_quiz_results_collection()
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        result = delete_module_content(
            learning_modules_coll,
            module_id,
            questions_collection=learning_q_coll,
            progress_collection=learning_progress_coll,
            quizzes_collection=learning_results_coll,
            users_collection=active_collection,
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        logger.info("AUDIT module_delete actor=%s module_id=%s", session.get("email"), module_id)
        return jsonify(result["data"]), result["status"]

    @app.route("/api/admin/enrollment-requests", methods=["GET"])
    def api_admin_enrollment_requests():
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.read"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        pending = list_pending_enrollment_requests(active_collection)
        err = _resolve_learning_modules_collection()
        if not err and learning_modules_coll is not None:
            module_ids = sorted({row.get("moduleId") for row in pending if row.get("moduleId")})
            titles: dict[str, str] = {}
            if module_ids:
                for doc in learning_modules_coll.find(
                    {"moduleId": {"$in": module_ids}},
                    {"_id": 0, "moduleId": 1, "title": 1},
                ):
                    mid = str(doc.get("moduleId") or "")
                    if mid:
                        titles[mid] = str(doc.get("title") or "")
            for row in pending:
                row["moduleTitle"] = titles.get(str(row.get("moduleId") or ""), "")
        return jsonify({"requests": pending}), 200

    @app.route("/api/admin/enrollment-requests/<user_id>/<module_id>/approve", methods=["POST"])
    def api_admin_approve_enrollment_request(user_id: str, module_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.write"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        result = review_enrollment_request(
            active_collection,
            user_id=user_id,
            module_id=module_id,
            approve=True,
            reviewer_email=_session_email(),
        )
        if not result.get("ok"):
            return jsonify({"error": result.get("error") or "could not approve request."}), result.get("status", 400)
        return jsonify(result.get("data") or {}), result.get("status", 200)

    @app.route("/api/admin/enrollment-requests/<user_id>/<module_id>/reject", methods=["POST"])
    def api_admin_reject_enrollment_request(user_id: str, module_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.write"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, users_err = _get_collection_or_error()
        if users_err:
            return users_err
        result = review_enrollment_request(
            active_collection,
            user_id=user_id,
            module_id=module_id,
            approve=False,
            reviewer_email=_session_email(),
        )
        if not result.get("ok"):
            return jsonify({"error": result.get("error") or "could not reject request."}), result.get("status", 400)
        return jsonify(result.get("data") or {}), result.get("status", 200)

    @app.route("/api/student/modules/<module_id>/questions", methods=["GET"])
    def api_student_module_questions(module_id: str):
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_questions_collections()
        if err:
            return err
        section_id = (request.args.get("sectionId") or "").strip()
        question_role = (request.args.get("questionRole") or "").strip()
        result = list_questions_for_module(
            learning_q_coll,
            module_id,
            section_id=section_id or None,
            question_role=question_role or None,
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route(
        "/api/student/modules/<module_id>/sections/<section_id>/practice-check",
        methods=["POST"],
    )
    def api_student_section_practice_check(module_id: str, section_id: str):
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_questions_collections()
        if err:
            return err
        payload = request.get_json(silent=True) or {}
        result = evaluate_practice_answers(
            learning_q_coll,
            module_id=module_id,
            section_id=section_id,
            payload=payload,
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        data = result.get("data") or {}
        summary = data.get("summary") or {}
        if summary.get("allCorrect"):
            _try_resolve_learning_progress_collection()
            active_user, _p = _load_current_user_and_profile()
            if (
                learning_progress_coll is not None
                and learning_modules_coll is not None
                and active_user
                and active_user.get("_id")
            ):
                mark_student_practice_completed(
                    learning_progress_coll,
                    learning_modules_coll,
                    user_id=active_user["_id"],
                    module_id=module_id,
                    section_id=section_id,
                )
        return jsonify(data), result["status"]

    @app.route("/api/student/modules/<module_id>/answers", methods=["POST"])
    def api_student_module_answers(module_id: str):
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_questions_collections()
        if err:
            return err
        err = _resolve_learning_modules_collection()
        if err:
            return err
        _try_resolve_learning_progress_collection()
        payload = request.get_json(silent=True) or {}
        active_user, _p = _load_current_user_and_profile()
        uid = active_user.get("_id") if active_user else None
        module_row = get_published_module(learning_modules_coll, module_id)
        if module_row and uid and learning_progress_coll is not None:
            phases = build_module_phase_progress(
                module_row,
                learning_progress_coll.find_one(
                    {"userId": uid, "moduleId": (module_id or "").strip()}
                ),
                practice_section_ids=_practice_ids_for_module(module_id),
            )
            if not phases.get("lessonsComplete"):
                return jsonify({"error": "Complete all lessons before taking the quiz."}), 403
            if not phases.get("practiceComplete"):
                return (
                    jsonify({"error": "Complete all practice questions before taking the quiz."}),
                    403,
                )
        try:
            result = evaluate_submission(
                learning_q_coll,
                learning_att_coll,
                learning_results_coll,
                user_email=_session_email(),
                module_id=module_id,
                payload=payload,
                progress_collection=learning_progress_coll,
                user_id=uid,
                modules_collection=learning_modules_coll,
            )
        except Exception as exc:
            logger.exception("api_student_module_answers failed")
            body: dict = {"error": "Unexpected server error while grading answers."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        try:
            _try_resolve_learning_history_collection()
            active_user, _ = _load_current_user_and_profile()
            if learning_history_coll is not None and active_user and active_user.get("_id"):
                summary = (result.get("data") or {}).get("summary") or {}
                module = get_published_module(learning_modules_coll, module_id) or {}
                log_quiz_submitted(
                    learning_history_coll,
                    user_id=active_user["_id"],
                    user_email=_session_email(),
                    module_id=module_id,
                    module_title=str(module.get("title") or module_id),
                    score_percent=int(summary.get("scorePercent") or 0),
                    submission_id=(result.get("data") or {}).get("submissionId"),
                )
        except Exception:
            logger.warning("Could not log quiz history for module %s", module_id, exc_info=True)
        return jsonify(result["data"]), result["status"]

    @app.route("/api/student/quiz-results/<submission_id>", methods=["GET"])
    def api_student_quiz_result_detail(submission_id: str):
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_collections()
        if err:
            return err
        try:
            result = get_quiz_result_detail(
                learning_results_coll,
                learning_att_coll,
                user_email=_session_email(),
                submission_id=submission_id,
            )
        except Exception as exc:
            logger.exception("api_student_quiz_result_detail failed")
            body: dict = {"error": "Unexpected server error while loading quiz result."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/api/student/quiz-results", methods=["GET"])
    def api_student_quiz_results_list():
        denied = _learner_session_error()
        if denied:
            return denied
        err = _resolve_learning_collections()
        if err:
            return err
        module_filter = request.args.get("module_id") or request.args.get("moduleId") or ""
        limit_raw = request.args.get("limit")
        limit_val = 50
        if limit_raw is not None and str(limit_raw).strip() != "":
            try:
                limit_val = int(limit_raw)
            except ValueError:
                return jsonify({"error": "limit must be an integer."}), 400
        try:
            result = list_quiz_results_for_user(
                learning_results_coll,
                user_email=_session_email(),
                module_id=module_filter or None,
                limit=limit_val,
            )
        except Exception as exc:
            logger.exception("api_student_quiz_results_list failed")
            body: dict = {"error": "Unexpected server error while loading quiz results."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/api/users", methods=["POST"])
    def create_user_endpoint():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        auth_req = _auth_requirements()
        try:
            _ensure_profiles_audit()
            result = create_user(
                active_collection,
                payload,
                profiles_collection=profiles_coll,
                audit_logs_collection=audit_logs_coll,
                request_audit={"ip_address": _client_ip()},
                roles_collection=roles_coll,
                require_gmail=auth_req["require_gmail"],
                require_verification=auth_req["require_registration_verification"],
            )
        except Exception as exc:
            logger.exception("create_user_endpoint failed")
            body: dict = {"error": "Unexpected server error during registration."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        data = dict(result.get("data") or {})
        verification_code = result.get("verificationCode")
        if verification_code:
            email = str(data.get("email") or payload.get("email") or "").strip()
            if auth_req["require_gmail"]:
                email = normalize_gmail(email)
            email_sent = _send_verification_code_email(email, verification_code, purpose="register")
            if not email_sent:
                logger.warning(
                    "Registration verification email failed for %s (code not shown to client)",
                    email,
                )
                return (
                    jsonify(
                        {
                            "error": (
                                "Could not send verification email. "
                                "The server needs Gmail SMTP configured in .env "
                                "(SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD). Restart the app after updating .env."
                            ),
                        }
                    ),
                    503,
                )
            data["emailSent"] = True
            data["message"] = (
                f"We sent a 4-digit code to {email}. Check your Gmail inbox and spam folder."
            )
        return jsonify(data), result["status"]

    @app.route("/api/users", methods=["GET"])
    def get_user_endpoint():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        email = request.args.get("email")
        user_id = request.args.get("user_id")
        result = get_user(active_collection, user_id=user_id, email=email)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/api/users/<user_id>", methods=["PUT"])
    def update_user_endpoint(user_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.write"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        _ensure_profiles_audit()
        result = update_user(
            active_collection,
            user_id=user_id,
            payload=payload,
            audit_logs_collection=audit_logs_coll,
            audit_context=_session_audit_context(),
            roles_collection=roles_coll,
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        logger.info(
            "AUDIT user_update actor=%s target_user_id=%s",
            session.get("email"),
            user_id,
        )
        return jsonify(result["data"]), result["status"]

    @app.route("/api/users/<user_id>", methods=["DELETE"])
    def delete_user_endpoint(user_id: str):
        denied = _privileged_session_error()
        if denied:
            return denied
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        try:
            oid = ObjectId(user_id)
        except InvalidId:
            return jsonify({"error": "user_id is invalid."}), 400
        target = active_collection.find_one({"_id": oid})
        if not target:
            return jsonify({"error": "user not found."}), 404
        if (target.get("email") or "").lower() == (session.get("email") or "").lower():
            return jsonify({"error": "cannot delete your own account."}), 403
        _ensure_profiles_audit()
        result = delete_user(
            active_collection,
            user_id=user_id,
            profiles_collection=profiles_coll,
            audit_logs_collection=audit_logs_coll,
            audit_context=_session_audit_context(),
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        logger.info(
            "AUDIT user_delete actor=%s target_user_id=%s target_email=%s",
            session.get("email"),
            user_id,
            target.get("email"),
        )
        return jsonify(result["data"]), result["status"]

    @app.route("/api/password-reset/request", methods=["POST"], endpoint="password_reset_request_endpoint")
    def password_reset_request():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        email = str(payload.get("email") or "").strip().lower()
        if not email:
            return jsonify({"error": "email is required."}), 400
        if "@" not in email:
            return jsonify({"error": "email is invalid."}), 400
        user = active_collection.find_one({"email": email})
        if not user:
            return (
                jsonify({"message": "If an account exists for that email, a reset link has been sent."}),
                200,
            )
        token = secrets.token_urlsafe(PASSWORD_RESET_TOKEN_BYTES)
        expires_at = datetime.now(timezone.utc) + PASSWORD_RESET_TTL
        active_collection.update_one(
            {"_id": user["_id"]},
            {"$set": {"resetPasswordToken": token, "resetPasswordExpiresAt": expires_at}},
        )
        reset_url = _password_reset_url(token)
        _send_password_reset_email(email, reset_url)
        return (
            jsonify(
                {
                    "message": "If an account exists for that email, a reset link has been sent.",
                    "resetUrl": reset_url,
                }
            ),
            200,
        )
        return _attach_theme_cookie(resp, user_theme)

    @app.route("/api/password-reset/confirm", methods=["POST"], endpoint="password_reset_confirm_endpoint")
    def password_reset_confirm():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        token = str(payload.get("token") or "").strip()
        password = str(payload.get("password") or "")
        if not token:
            return jsonify({"error": "token is required."}), 400
        if len(password) < 8:
            return jsonify({"error": "password must be at least 8 characters."}), 400
        user = _find_user_by_reset_token(active_collection, token)
        if not user or not _utc_expiry_is_valid(user.get("resetPasswordExpiresAt")):
            return jsonify({"error": "Reset token is invalid or expired."}), 400
        active_collection.update_one(
            {"_id": user["_id"]},
            {
                "$set": {"passwordHash": hash_password(password)},
                "$unset": {"resetPasswordToken": "", "resetPasswordExpiresAt": ""},
            },
        )
        return jsonify({"ok": True, "message": "Password reset successfully."}), 200

    @app.route("/api/session/login", methods=["POST"])
    def session_login():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        auth_req = _auth_requirements()
        result = authenticate_user(
            active_collection,
            payload,
            require_gmail=auth_req["require_gmail"],
        )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        data = result["data"]
        remember_me = bool(payload.get("rememberMe"))
        return _establish_session(data, remember_me)

    @app.route("/api/session/logout", methods=["POST"])
    def session_logout():
        session.clear()
        return jsonify({"ok": True}), 200

    @app.route("/api/dashboard", methods=["GET"])
    def api_dashboard():
        """JSON for the post-login dashboard: welcome copy, identity, and role-based module links."""
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401
        user_name = (session.get("userName") or "").strip()
        role = _current_role()

        display_name = user_name or (email.split("@")[0] if "@" in email else email) or "User"
        _user, profile = _load_current_user_and_profile()
        if profile and profile.get("displayName"):
            display_name = str(profile.get("displayName") or "").strip() or display_name
        welcome_text = f"Welcome back, {display_name}"

        if role in PRIVILEGED_ROLES:
            # Admin UI already includes add/list/edit on this page — no duplicate module links.
            modules = []
        else:
            # Student dashboard page is the user's home; no extra nav to the public "/" page.
            modules = []

        return jsonify(
            {
                "welcomeText": welcome_text,
                "displayName": display_name,
                "email": email,
                "userName": user_name,
                "role": role,
                "profile": {
                    "photoUrl": (profile or {}).get("photoUrl"),
                    "theme": theme_from_profile(profile),
                },
                "modules": modules,
            }
        )

    @app.route("/api/student/home", methods=["GET"])
    def api_student_home():
        """Learner dashboard: profile, stats, progress, history, and learning-module entry points (JSON)."""
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return jsonify({"error": "staff users should use the admin dashboard."}), 403
        payload = _build_student_home_payload()
        if payload is None:
            return jsonify({"error": "could not load dashboard."}), 503
        return jsonify(payload)

    @app.route("/api/student/learning-progress", methods=["GET", "POST"])
    def api_student_learning_progress():
        """Read aggregated progress (GET) or persist last viewed section (POST)."""
        denied = _learner_session_error()
        if denied:
            return denied
        _try_resolve_learning_progress_collection()
        if learning_progress_coll is None:
            return jsonify({"error": "progress tracking unavailable."}), 503
        err = _resolve_learning_modules_collection()
        if err:
            return err
        active_user, _p = _load_current_user_and_profile()
        if not active_user or not active_user.get("_id"):
            return jsonify({"error": "user not found."}), 404

        if request.method == "GET":
            payload = build_student_learning_progress_payload(
                learning_progress_coll,
                learning_modules_coll,
                user_id=active_user["_id"],
            )
            return jsonify(payload), 200

        body = request.get_json(silent=True) or {}
        mid = str(body.get("moduleId") or "")
        sid = str(body.get("sectionId") or "")
        if body.get("lessonCompleted") is True:
            result = mark_student_lesson_completed(
                learning_progress_coll,
                learning_modules_coll,
                user_id=active_user["_id"],
                module_id=mid,
                section_id=sid,
            )
        elif body.get("sectionCompleted") is True:
            module_row = get_published_module(learning_modules_coll, mid)
            if module_row:
                phases = build_module_phase_progress(
                    module_row,
                    learning_progress_coll.find_one(
                        {"userId": active_user["_id"], "moduleId": mid}
                    ),
                    practice_section_ids=_practice_ids_for_module(mid),
                )
                if not phases.get("lessonsComplete"):
                    return (
                        jsonify({"error": "Complete all lessons before taking the quiz."}),
                        403,
                    )
                if not phases.get("practiceComplete"):
                    return (
                        jsonify(
                            {"error": "Complete all practice questions before taking the quiz."}
                        ),
                        403,
                    )
            result = mark_student_section_completed(
                learning_progress_coll,
                learning_modules_coll,
                user_id=active_user["_id"],
                module_id=mid,
                section_id=sid,
            )
        else:
            result = upsert_student_section_progress(
                learning_progress_coll,
                learning_modules_coll,
                user_id=active_user["_id"],
                module_id=mid,
                section_id=sid,
            )
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        try:
            _try_resolve_learning_history_collection()
            if learning_history_coll is not None:
                log_section_viewed(
                    learning_history_coll,
                    learning_modules_coll,
                    user_id=active_user["_id"],
                    user_email=_session_email(),
                    module_id=str(body.get("moduleId") or ""),
                    section_id=str(body.get("sectionId") or ""),
                )
        except Exception:
            logger.warning("Could not log section history for user progress", exc_info=True)
        return jsonify({"ok": True}), 200

    @app.route("/api/profile", methods=["GET", "PUT"])
    def api_profile():
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401

        user, profile = _load_current_user_and_profile()
        if user is None:
            return jsonify({"error": "user not found."}), 404

        if request.method == "GET":
            resolved_theme = theme_from_profile(profile) if profile else normalize_theme(session.get("theme"))
            return (
                jsonify(
                    {
                        "email": email,
                        "userName": session.get("userName", ""),
                        "role": _current_role(),
                        "displayName": (profile or {}).get("displayName") or session.get("userName", ""),
                        "photoUrl": (profile or {}).get("photoUrl"),
                        "theme": resolved_theme or DEFAULT_THEME,
                    }
                ),
                200,
            )

        payload = request.get_json(silent=True) or {}
        has_display_name = "displayName" in payload
        has_photo_url = "photoUrl" in payload
        has_theme = "theme" in payload
        if not has_display_name and not has_photo_url and not has_theme:
            return jsonify({"error": "displayName, photoUrl, or theme is required."}), 400

        normalized_display_name = None
        if has_display_name:
            normalized_display_name, err = _normalize_display_name(payload.get("displayName"))
            if err:
                return jsonify({"error": err}), 400

        normalized_photo_url = None
        if has_photo_url:
            normalized_photo_url, err = _normalize_photo_url(payload.get("photoUrl"))
            if err:
                return jsonify({"error": err}), 400

        normalized_theme = None
        if has_theme:
            normalized_theme = normalize_theme(payload.get("theme"))
            if not normalized_theme:
                return jsonify({"error": "theme must be dark or light."}), 400

        _ensure_profiles_audit()
        if profiles_coll is None:
            return jsonify({"error": "profile store unavailable."}), 503

        existing = profiles_coll.find_one({"userId": user["_id"]})
        now = datetime.now(timezone.utc)
        if existing:
            updates = {"updatedAt": now}
            unsets = {}
            if has_display_name:
                if normalized_display_name is None:
                    unsets["displayName"] = ""
                else:
                    updates["displayName"] = normalized_display_name
            if has_photo_url:
                if normalized_photo_url is None:
                    unsets["photoUrl"] = ""
                else:
                    updates["photoUrl"] = normalized_photo_url
            if has_theme:
                updates["theme"] = normalized_theme
            update_doc = {"$set": updates}
            if unsets:
                update_doc["$unset"] = unsets
            profiles_coll.update_one({"_id": existing["_id"]}, update_doc)
        else:
            new_doc = {
                "userId": user["_id"],
                "preferredLanguage": "en",
                "createdAt": now,
                "updatedAt": now,
            }
            if has_display_name and normalized_display_name is not None:
                new_doc["displayName"] = normalized_display_name
            if has_photo_url and normalized_photo_url is not None:
                new_doc["photoUrl"] = normalized_photo_url
            if has_theme:
                new_doc["theme"] = normalized_theme
            profiles_coll.insert_one(new_doc)

        refreshed_profile = profiles_coll.find_one({"userId": user["_id"]}) or {}
        theme = theme_from_profile(refreshed_profile)
        session["theme"] = theme
        response = jsonify(
            {
                "ok": True,
                "email": email,
                "userName": session.get("userName", ""),
                "role": _current_role(),
                "displayName": refreshed_profile.get("displayName") or session.get("userName", ""),
                "photoUrl": refreshed_profile.get("photoUrl"),
                "theme": theme,
            }
        )
        return _attach_theme_cookie(response, theme), 200

    @app.route("/api/profile/password", methods=["POST"])
    def api_profile_password():
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401

        user, _profile = _load_current_user_and_profile()
        if user is None:
            return jsonify({"error": "user not found."}), 404

        payload = request.get_json(silent=True) or {}
        users_coll, err_resp = _get_collection_or_error()
        if err_resp is not None:
            return err_resp

        result = change_own_password(
            users_coll,
            user_id=user["_id"],
            current_password=str(payload.get("currentPassword") or ""),
            new_password=str(payload.get("newPassword") or ""),
        )
        if not result.get("ok"):
            return jsonify({"error": result.get("error") or "could not change password."}), result.get(
                "status", 400
            )
        return jsonify({"ok": True}), 200

    @app.route("/api/profile/theme", methods=["GET", "PUT"])
    def api_profile_theme():
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401
        user, profile = _load_current_user_and_profile()
        if user is None:
            return jsonify({"error": "user not found."}), 404
        if request.method == "GET":
            theme = theme_from_profile(profile) if profile else normalize_theme(session.get("theme"))
            theme = theme or DEFAULT_THEME
            response = jsonify({"theme": theme})
            return _attach_theme_cookie(response, theme), 200
        payload = request.get_json(silent=True) or {}
        theme = normalize_theme(payload.get("theme"))
        if not theme:
            return jsonify({"error": "theme must be dark or light."}), 400
        _ensure_profiles_audit()
        if profiles_coll is None:
            return jsonify({"error": "profile store unavailable."}), 503
        now = datetime.now(timezone.utc)
        existing = profiles_coll.find_one({"userId": user["_id"]})
        if existing:
            profiles_coll.update_one(
                {"_id": existing["_id"]},
                {"$set": {"theme": theme, "updatedAt": now}},
            )
        else:
            profiles_coll.insert_one(
                {
                    "userId": user["_id"],
                    "preferredLanguage": "en",
                    "theme": theme,
                    "createdAt": now,
                    "updatedAt": now,
                }
            )
        session["theme"] = theme
        response = jsonify({"ok": True, "theme": theme})
        return _attach_theme_cookie(response, theme), 200

    @app.route("/api/profile/photo", methods=["POST"])
    def api_profile_photo_upload():
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401
        user, _profile = _load_current_user_and_profile()
        if user is None:
            return jsonify({"error": "user not found."}), 404
        _ensure_profiles_audit()
        if profiles_coll is None:
            return jsonify({"error": "profile store unavailable."}), 503

        photo_url, err = _save_profile_photo_file(user.get("_id"), request.files.get("photo"))
        if err:
            return jsonify({"error": err}), 400

        existing = profiles_coll.find_one({"userId": user["_id"]})
        now = datetime.now(timezone.utc)
        if existing:
            profiles_coll.update_one(
                {"_id": existing["_id"]},
                {"$set": {"photoUrl": photo_url, "updatedAt": now}},
            )
        else:
            profiles_coll.insert_one(
                {
                    "userId": user["_id"],
                    "preferredLanguage": "en",
                    "photoUrl": photo_url,
                    "createdAt": now,
                    "updatedAt": now,
                }
            )
        return jsonify({"ok": True, "photoUrl": photo_url}), 200

    @app.route("/api/session/me", methods=["GET"])
    def session_me():
        if not _session_email():
            return (
                jsonify({"authenticated": False, "error": "authentication required."}),
                401,
            )
        return (
            jsonify(
                {
                    "authenticated": True,
                    "email": session["email"],
                    "userName": session.get("userName", ""),
                    "userId": session.get("userId", ""),
                    "role": _current_role(),
                }
            ),
            200,
        )

    @app.route("/api/admin/users", methods=["GET", "POST"])
    def admin_list_registered_users():
        if not _session_email():
            return jsonify({"error": "authentication required."}), 401
        if not _has_permission("users.read"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        if request.method == "POST":
            payload = request.get_json(silent=True) or {}
            try:
                if not _has_permission("users.write"):
                    return jsonify({"error": "forbidden."}), 403
                _ensure_profiles_audit()
                result = admin_create_user(
                    active_collection,
                    payload,
                    profiles_collection=profiles_coll,
                    audit_logs_collection=audit_logs_coll,
                    audit_context=_session_audit_context(),
                    roles_collection=roles_coll,
                )
            except Exception as exc:
                logger.exception("admin_create_user failed")
                body: dict = {"error": "Unexpected server error while creating user."}
                if current_app.debug:
                    body["detail"] = str(exc)
                return jsonify(body), 500
            if not result["ok"]:
                return jsonify({"error": result["error"]}), result["status"]
            logger.info(
                "AUDIT user_create actor=%s new_email=%s new_role=%s",
                session.get("email"),
                (result["data"] or {}).get("email"),
                (result["data"] or {}).get("role"),
            )
            return jsonify(result["data"]), result["status"]
        result = list_registered_users(active_collection, current_email=_session_email())
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        users_payload = (result.get("data") or {}).get("users") or []
        for row in users_payload:
            row["photoUrl"] = None
        _ensure_profiles_audit()
        if profiles_coll is not None:
            for row in users_payload:
                user_id = (row.get("id") or "").strip()
                if not user_id:
                    continue
                try:
                    prof = profiles_coll.find_one({"userId": ObjectId(user_id)}) or {}
                except Exception:
                    prof = {}
                row["photoUrl"] = prof.get("photoUrl")
        return jsonify(result["data"]), result["status"]

    @app.route("/api/admin/students/<user_id>/analytics", methods=["GET"])
    def api_admin_student_analytics(user_id: str):
        """Staff: profile, module progress, and quiz summaries for one student."""
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.read"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        err = _resolve_learning_modules_collection()
        if err:
            return err
        _try_resolve_learning_progress_collection()
        err = _resolve_learning_collections()
        if err:
            return err
        if learning_progress_coll is None:
            return jsonify({"error": "progress tracking unavailable."}), 503
        _try_resolve_learning_history_collection()
        _ensure_profiles_audit()
        limit_raw = request.args.get("limit")
        limit_val = 50
        if limit_raw is not None and str(limit_raw).strip() != "":
            try:
                limit_val = int(limit_raw)
            except ValueError:
                return jsonify({"error": "limit must be an integer."}), 400
        try:
            result = get_student_analytics_for_admin(
                active_collection,
                user_id=user_id,
                progress_collection=learning_progress_coll,
                modules_collection=learning_modules_coll,
                quiz_results_collection=learning_results_coll,
                profiles_collection=profiles_coll,
                history_collection=learning_history_coll,
                quiz_limit=limit_val,
            )
        except Exception as exc:
            logger.exception("api_admin_student_analytics failed")
            body: dict = {"error": "Unexpected server error while loading student analytics."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route(
        "/api/admin/students/<user_id>/quiz-results/<submission_id>",
        methods=["GET"],
    )
    def api_admin_student_quiz_result_detail(user_id: str, submission_id: str):
        """Staff: one quiz submission with per-question attempts for a student."""
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.read"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        err = _resolve_learning_collections()
        if err:
            return err
        try:
            result = get_student_quiz_result_for_admin(
                active_collection,
                user_id=user_id,
                submission_id=submission_id,
                quiz_results_collection=learning_results_coll,
                attempts_collection=learning_att_coll,
            )
        except Exception as exc:
            logger.exception("api_admin_student_quiz_result_detail failed")
            body: dict = {"error": "Unexpected server error while loading quiz result."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/api/health", methods=["GET"])
    @app.route("/api/health/db", methods=["GET"])
    def database_health():
        """Human-friendly JSON; use full path /api/health/db — /api/health is a short alias."""
        ok = manager.check_connection()
        payload: dict = {
            "status": "ok" if ok else "error",
            "mongodb": "reachable" if ok else "unreachable",
            "database": resolve_database_name(),
            "collectionCount": len(all_active_collections()),
            "groups": DB_GROUPS,
            "collections": all_active_collections(),
        }
        if not ok:
            payload["error"] = "database connection unavailable."
        return jsonify(payload), (200 if ok else 503)

    return app
