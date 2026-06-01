import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from flask import (
    Flask,
    current_app,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

from app_core.db import (
    AUDIT_LOGS_COLLECTION,
    LEARNING_MODULES_COLLECTION,
    LEARNING_QUESTION_ATTEMPTS_COLLECTION,
    LEARNING_QUESTIONS_COLLECTION,
    LEARNING_QUIZ_RESULTS_COLLECTION,
    LEARNING_PROGRESS_COLLECTION,
    LEARNING_HISTORY_COLLECTION,
    ROLE_PERMISSIONS_COLLECTION,
    ROLES_COLLECTION,
    USER_PROFILES_COLLECTION,
    USER_ROLES_COLLECTION,
    USERS_COLLECTION,
    MongoConnectionManager,
    resolve_database_name,
)
from bson import ObjectId
from bson.errors import InvalidId

from app_core.learning.admin_analytics_service import (
    get_student_analytics_for_admin,
    get_student_quiz_result_for_admin,
)
from app_core.learning.questions_service import (
    evaluate_practice_answers,
    evaluate_submission,
    get_quiz_result_detail,
    list_questions_for_module,
    list_quiz_results_for_user,
)
from app_core.learning.modules_service import (
    get_published_module,
    list_all_modules_for_admin,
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
from app_core.learning.progress_service import (
    build_resume_snapshot,
    build_student_learning_progress_payload,
    mark_student_section_completed,
    upsert_student_section_progress,
)
from app_core.system_entities import append_audit_log
from app_core.user_service import (
    DEFAULT_REGISTRATION_ROLE,
    PRIVILEGED_ROLES,
    admin_create_user,
    authenticate_user,
    create_user,
    delete_user,
    get_user,
    list_recent_modules,
    list_registered_users,
    normalize_role,
    record_recent_module_access,
    update_user,
)

logger = logging.getLogger(__name__)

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

    manager = db_manager or MongoConnectionManager()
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
    user_roles_coll = None
    role_permissions_coll = None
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

    def _load_current_user_and_profile():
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
        return user, profile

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
        nonlocal learning_q_coll, learning_att_coll, learning_results_coll
        if learning_q_coll is not None and learning_att_coll is not None and learning_results_coll is not None:
            return None
        try:
            if learning_q_coll is None:
                learning_q_coll = manager.get_learning_questions_collection()
            if learning_att_coll is None:
                learning_att_coll = manager.get_learning_question_attempts_collection()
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

    def _resolve_user_roles_collection_optional():
        nonlocal user_roles_coll
        if using_injected_users_store:
            return None
        if not hasattr(manager, "get_user_roles_collection"):
            return None
        if user_roles_coll is not None:
            return user_roles_coll
        try:
            user_roles_coll = manager.get_user_roles_collection()
            return user_roles_coll
        except ConnectionError:
            return None

    def _resolve_role_permissions_collection_optional():
        nonlocal role_permissions_coll
        if using_injected_users_store:
            return None
        if not hasattr(manager, "get_role_permissions_collection"):
            return None
        if role_permissions_coll is not None:
            return role_permissions_coll
        try:
            role_permissions_coll = manager.get_role_permissions_collection()
            return role_permissions_coll
        except ConnectionError:
            return None

    def _current_role() -> str:
        email = _session_email()
        fallback_role = normalize_role(session.get("role"), fallback=DEFAULT_REGISTRATION_ROLE)
        if not email:
            return fallback_role
        if fallback_role in PRIVILEGED_ROLES:
            # Keep session-level privileged role authoritative until explicit role switch.
            return fallback_role
        active_collection, _ = _get_collection_or_error()
        if active_collection is None:
            return fallback_role
        user_roles_collection = _resolve_user_roles_collection_optional()
        if user_roles_collection is None:
            return fallback_role
        user = active_collection.find_one({"email": email}, {"_id": 1})
        if not user or not user.get("_id"):
            return fallback_role
        mapping = user_roles_collection.find_one({"userId": user["_id"]}, {"roleKey": 1})
        if not mapping:
            return fallback_role
        mapped_role = normalize_role(mapping.get("roleKey"), fallback=fallback_role)
        return mapped_role if mapped_role else fallback_role

    def _has_permission(permission_key: str) -> bool:
        role = _current_role()
        fallback_allowed = permission_key in ROLE_FALLBACK_PERMISSIONS.get(role, set())
        role_permissions_collection = _resolve_role_permissions_collection_optional()
        if role_permissions_collection is None:
            return fallback_allowed
        found = role_permissions_collection.find_one(
            {"roleKey": role, "permissionKey": permission_key},
            {"_id": 1},
        )
        if found:
            return True
        return fallback_allowed

    def _html_no_cache(template: str):
        """Send HTML with cache disabled so template edits show up immediately."""
        response = make_response(render_template(template))
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    def _redirect_to_login():
        return redirect(url_for("login_page"))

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

    @app.route("/", methods=["GET"])
    def index():
        return _html_no_cache("home.html")

    def _register_form():
        return _html_no_cache("register.html")

    app.add_url_rule("/join", view_func=_register_form, methods=["GET"], endpoint="join_page")
    app.add_url_rule("/register", view_func=_register_form, methods=["GET"], endpoint="register_page")
    app.add_url_rule("/signup", view_func=_register_form, methods=["GET"], endpoint="signup_page")

    @app.route("/login", methods=["GET"])
    def login_page():
        return _html_no_cache("login.html")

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
        return _html_no_cache("dashboard_student.html")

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
        response = make_response(
            render_template("dashboard_admin.html", module_titles=LEARNING_MODULE_TITLES)
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/learn/<module_id>", methods=["GET"])
    def student_module_page(module_id: str):
        """Authenticated learner module page with section navigation."""
        if not _session_email():
            return _redirect_to_login()
        role = _current_role()
        if role in PRIVILEGED_ROLES:
            return redirect(url_for("dashboard_admin"))

        err = _resolve_learning_modules_collection()
        if err:
            return err
        module = get_published_module(learning_modules_coll, module_id)
        if not module:
            return _html_no_cache("dashboard_student.html")

        initial_section_id = (request.args.get("section") or "").strip()
        initial_lesson_step = (request.args.get("step") or "").strip().lower()
        if initial_lesson_step not in ("read", "practice", "quiz"):
            initial_lesson_step = ""

        _try_resolve_learning_progress_collection()
        user, _ = _load_current_user_and_profile()
        if learning_progress_coll is not None and learning_modules_coll is not None and user and user.get("_id"):
            mid_nav = str(module.get("id") or "").strip()
            sec_nav = initial_section_id
            if not sec_nav:
                secs = module.get("sections") or []
                if secs:
                    sec_nav = str((secs[0].get("sectionId") or secs[0].get("id") or "")).strip()
            if mid_nav and sec_nav:
                upsert_student_section_progress(
                    learning_progress_coll,
                    learning_modules_coll,
                    user_id=user["_id"],
                    module_id=mid_nav,
                    section_id=sec_nav,
                )

        _ph = "0" * 24
        _detail_url = url_for("student_quiz_result_page", submission_id=_ph)
        quiz_result_url_prefix = _detail_url[: -len(_ph)] if len(_detail_url) >= len(_ph) else _detail_url

        try:
            active_users_collection, _ = _get_collection_or_error()
            if active_users_collection is not None:
                record_recent_module_access(
                    active_users_collection,
                    user_email=_session_email(),
                    module_id=module["id"],
                    module_title=module["title"],
                    module_href=url_for("student_module_page", module_id=module["id"]),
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

        response = make_response(
            render_template(
                "module_learning.html",
                module_title=module["title"],
                module_description=module["description"],
                module_id=module["id"],
                module_sections=module["sections"],
                module_details_api_url=url_for("api_student_module_details", module_id=module_id),
                questions_api_url=url_for("api_student_module_questions", module_id=module_id),
                answers_api_url=url_for("api_student_module_answers", module_id=module_id),
                quiz_result_url_prefix=quiz_result_url_prefix,
                initial_section_id=initial_section_id,
                initial_lesson_step=initial_lesson_step,
                progress_save_url=url_for("api_student_learning_progress"),
            )
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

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
        return jsonify({"learningModules": modules}), 200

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
        progress_payload: dict = {
            "sectionIdsSeen": [],
            "sectionIdsCompleted": [],
            "lastSectionId": None,
        }
        _try_resolve_learning_progress_collection()
        active_user, _p = _load_current_user_and_profile()
        if (
            active_user
            and learning_progress_coll is not None
            and active_user.get("_id") is not None
        ):
            row = learning_progress_coll.find_one(
                {"userId": active_user["_id"], "moduleId": (module_id or "").strip()}
            )
            if isinstance(row, dict):
                progress_payload = {
                    "sectionIdsSeen": list(row.get("sectionIdsSeen") or []),
                    "sectionIdsCompleted": list(row.get("sectionIdsCompleted") or []),
                    "lastSectionId": row.get("lastSectionId"),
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

    @app.route("/api/admin/modules", methods=["GET"])
    def api_admin_modules():
        denied = _privileged_session_error()
        if denied:
            return denied
        if not _has_permission("users.read"):
            return jsonify({"error": "forbidden."}), 403
        err = _resolve_learning_modules_collection()
        if err:
            return err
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
        return jsonify(result["data"]), result["status"]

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
        return jsonify(result["data"]), result["status"]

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
        try:
            _ensure_profiles_audit()
            result = create_user(
                active_collection,
                payload,
                user_roles_collection=_resolve_user_roles_collection_optional(),
                profiles_collection=profiles_coll,
                audit_logs_collection=audit_logs_coll,
                request_audit={"ip_address": _client_ip()},
                roles_collection=roles_coll,
            )
        except Exception as exc:
            logger.exception("create_user_endpoint failed")
            body: dict = {"error": "Unexpected server error during registration."}
            if current_app.debug:
                body["detail"] = str(exc)
            return jsonify(body), 500
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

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
            user_roles_collection=_resolve_user_roles_collection_optional(),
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
            user_roles_collection=_resolve_user_roles_collection_optional(),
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

    @app.route("/api/session/login", methods=["POST"])
    def session_login():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        result = authenticate_user(active_collection, payload)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        data = result["data"]
        remember_me = bool(payload.get("rememberMe"))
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
        return (
            jsonify(
                {
                    "email": data["email"],
                    "userName": data.get("userName", ""),
                    "role": data["role"],
                    "redirect": data["redirect"],
                    "id": data.get("id", ""),
                }
            ),
            200,
        )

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

        user_name = (session.get("userName") or "").strip()
        display_name = user_name or (email.split("@")[0] if "@" in email else email) or "User"
        _user, profile = _load_current_user_and_profile()
        if profile and profile.get("displayName"):
            display_name = str(profile.get("displayName") or "").strip() or display_name
        welcome_text = f"Welcome back, {display_name}"

        err = _resolve_learning_modules_collection()
        if err:
            return err
        learning_modules = list_published_modules(learning_modules_coll)
        for module in learning_modules:
            module["href"] = (
                url_for("student_module_page", module_id=module["id"])
                if (module.get("status") or "").lower() != "soon"
                else "#"
            )

        _try_resolve_learning_progress_collection()
        resume_payload: dict = {"available": False}
        progress_snapshot = {
            "overallProgressPercent": 0,
            "modulesStarted": 0,
            "lessonsCompleted": 0,
            "byModule": [],
        }
        user_doc = _user
        if user_doc and learning_progress_coll is not None and user_doc.get("_id") is not None:
            snap = build_resume_snapshot(
                learning_progress_coll,
                learning_modules_coll,
                user_id=user_doc["_id"],
            )
            if snap.get("available"):
                resume_kwargs: dict[str, str] = {
                    "module_id": snap["moduleId"],
                    "section": snap["sectionId"],
                }
                lesson_step = str(snap.get("lessonStep") or "").strip().lower()
                if lesson_step in ("practice", "quiz"):
                    resume_kwargs["step"] = lesson_step
                resume_payload = {
                    "available": True,
                    "moduleId": snap["moduleId"],
                    "sectionId": snap["sectionId"],
                    "moduleTitle": snap["moduleTitle"],
                    "sectionTitle": snap["sectionTitle"],
                    "resumeHref": url_for("student_module_page", **resume_kwargs),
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

        by_mid = {row["moduleId"]: row for row in (progress_snapshot.get("byModule") or [])}
        for module in learning_modules:
            mid = str(module.get("id") or "").strip()
            row = by_mid.get(mid) if mid else None
            if row:
                module["completionPercent"] = int(row.get("completionPercent") or 0)
                module["sectionsSeenCount"] = int(row.get("sectionsSeenCount") or 0)
                module["sectionCount"] = int(row.get("sectionCount") or 0)
                q = row.get("lastQuizScorePercent")
                module["quizScorePercent"] = q if isinstance(q, int) else None
            else:
                module["completionPercent"] = 0
                module["sectionsSeenCount"] = 0
                module["sectionCount"] = 0
                module["quizScorePercent"] = None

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

        return jsonify(
            {
                "welcomeText": welcome_text,
                "displayName": display_name,
                "profile": {
                    "email": email,
                    "userName": user_name,
                    "role": role,
                    "photoUrl": (profile or {}).get("photoUrl"),
                },
                "stats": {
                    "lessonsCompleted": progress_snapshot.get("lessonsCompleted") or 0,
                    "modulesStarted": progress_snapshot.get("modulesStarted") or 0,
                    "hoursTotal": 0,
                    "streakDays": 0,
                },
                "progressPercent": progress_snapshot.get("overallProgressPercent") or 0,
                "progress": progress_snapshot,
                "history": history_rows,
                "learningModules": learning_modules,
                "resume": resume_payload,
            }
        )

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
        if body.get("sectionCompleted") is True:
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
            return (
                jsonify(
                    {
                        "email": email,
                        "userName": session.get("userName", ""),
                        "role": _current_role(),
                        "displayName": (profile or {}).get("displayName") or session.get("userName", ""),
                        "photoUrl": (profile or {}).get("photoUrl"),
                    }
                ),
                200,
            )

        payload = request.get_json(silent=True) or {}
        if "photoUrl" not in payload:
            return jsonify({"error": "photoUrl is required."}), 400
        normalized_photo_url, err = _normalize_photo_url(payload.get("photoUrl"))
        if err:
            return jsonify({"error": err}), 400

        if profiles_coll is None:
            return jsonify({"error": "profile store unavailable."}), 503

        existing = profiles_coll.find_one({"userId": user["_id"]})
        now = datetime.now(timezone.utc)
        if existing:
            updates = {"updatedAt": now}
            if normalized_photo_url is None:
                updates["photoUrl"] = None
            else:
                updates["photoUrl"] = normalized_photo_url
            profiles_coll.update_one({"_id": existing["_id"]}, {"$set": updates})
        else:
            new_doc = {
                "userId": user["_id"],
                "preferredLanguage": "en",
                "createdAt": now,
                "updatedAt": now,
            }
            if normalized_photo_url is not None:
                new_doc["photoUrl"] = normalized_photo_url
            profiles_coll.insert_one(new_doc)

        return jsonify({"ok": True, "photoUrl": normalized_photo_url}), 200

    @app.route("/api/profile/photo", methods=["POST"])
    def api_profile_photo_upload():
        email = _session_email()
        if not email:
            return jsonify({"error": "authentication required."}), 401
        user, _profile = _load_current_user_and_profile()
        if user is None:
            return jsonify({"error": "user not found."}), 404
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
                    user_roles_collection=_resolve_user_roles_collection_optional(),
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
        result = list_registered_users(active_collection)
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
            "collection": USERS_COLLECTION,
            "collections": {
                "users": USERS_COLLECTION,
                "roles": ROLES_COLLECTION,
                "user_roles": USER_ROLES_COLLECTION,
                "role_permissions": ROLE_PERMISSIONS_COLLECTION,
                "user_profiles": USER_PROFILES_COLLECTION,
                "audit_logs": AUDIT_LOGS_COLLECTION,
                "learning_modules": LEARNING_MODULES_COLLECTION,
                "learning_questions": LEARNING_QUESTIONS_COLLECTION,
                "learning_question_attempts": LEARNING_QUESTION_ATTEMPTS_COLLECTION,
                "learning_quiz_results": LEARNING_QUIZ_RESULTS_COLLECTION,
                "learning_progress": LEARNING_PROGRESS_COLLECTION,
                "learning_history": LEARNING_HISTORY_COLLECTION,
            },
        }
        if not ok:
            payload["error"] = "database connection unavailable."
        return jsonify(payload), (200 if ok else 503)

    return app
