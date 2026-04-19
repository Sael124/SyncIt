import logging
import os
from datetime import timedelta
from typing import Any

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

from db import DATABASE_NAME, USERS_COLLECTION, MongoConnectionManager
from bson import ObjectId
from bson.errors import InvalidId

from user_service import (
    admin_create_user,
    authenticate_user,
    create_user,
    delete_user,
    get_user,
    list_registered_users,
    update_user,
)

logger = logging.getLogger(__name__)


def create_app(users_collection: Any = None, db_manager: Any = None) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.url_map.strict_slashes = False
    app.secret_key = os.environ.get(
        "FLASK_SECRET_KEY",
        os.environ.get("SECRET_KEY", "dev-flask-secret-change-me"),
    )

    # Signed cookie session: sliding expiration while the user is active (session.permanent + modified).
    _lifetime_h = int(os.environ.get("SESSION_LIFETIME_HOURS", "24"))
    _lifetime_h = max(1, min(_lifetime_h, 24 * 30))
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=_lifetime_h)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if os.environ.get("SESSION_COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes"):
        app.config["SESSION_COOKIE_SECURE"] = True

    manager = db_manager or MongoConnectionManager()
    collection = users_collection

    if collection is None:
        try:
            collection = manager.get_users_collection()
        except ConnectionError:
            collection = None

    def _get_collection_or_error():
        nonlocal collection
        if collection is not None:
            return collection, None
        try:
            collection = manager.get_users_collection()
            return collection, None
        except ConnectionError:
            return None, (jsonify({"error": "database connection unavailable."}), 503)

    def _html_no_cache(template: str):
        """Send HTML with cache disabled so template edits show up immediately."""
        response = make_response(render_template(template))
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    def _redirect_to_login():
        return redirect(url_for("login_page"))

    def _privileged_session_error():
        if not session.get("email"):
            return jsonify({"error": "authentication required."}), 401
        if (session.get("role") or "").lower() not in ("admin", "lecturer"):
            return jsonify({"error": "forbidden."}), 403
        return None

    @app.before_request
    def _refresh_logged_in_session():
        """Keep the session cookie renewed while the user has a valid login (sliding window)."""
        if request.path.startswith("/static"):
            return
        if not session.get("email"):
            return
        session.permanent = True
        session.modified = True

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
        if not session.get("email"):
            return _redirect_to_login()
        role = (session.get("role") or "").lower()
        if role in ("admin", "lecturer"):
            return redirect(url_for("dashboard_admin"))
        return _html_no_cache("dashboard_student.html")

    @app.route("/dashboard/lecturer", methods=["GET"])
    def dashboard_lecturer():
        """Legacy URL; lecturers use the admin dashboard."""
        if not session.get("email"):
            return _redirect_to_login()
        role = (session.get("role") or "").lower()
        if role in ("student", "user"):
            return redirect(url_for("dashboard_student"))
        return redirect(url_for("dashboard_admin"))

    @app.route("/dashboard/admin", methods=["GET"])
    def dashboard_admin():
        if not session.get("email"):
            return _redirect_to_login()
        role = (session.get("role") or "").lower()
        if role not in ("admin", "lecturer"):
            return redirect(url_for("dashboard_student"))
        return _html_no_cache("dashboard_admin.html")

    @app.route("/api/users", methods=["POST"])
    def create_user_endpoint():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        try:
            result = create_user(active_collection, payload)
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
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        result = update_user(active_collection, user_id=user_id, payload=payload)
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
        result = delete_user(active_collection, user_id=user_id)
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
        session.permanent = True
        session["email"] = data["email"]
        session["userName"] = data.get("userName", "")
        session["role"] = data["role"]
        return (
            jsonify(
                {
                    "email": data["email"],
                    "userName": data.get("userName", ""),
                    "role": data["role"],
                    "redirect": data["redirect"],
                }
            ),
            200,
        )

    @app.route("/api/session/logout", methods=["POST"])
    def session_logout():
        session.clear()
        return jsonify({"ok": True}), 200

    @app.route("/api/session/me", methods=["GET"])
    def session_me():
        if not session.get("email"):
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
                    "role": session.get("role", ""),
                }
            ),
            200,
        )

    @app.route("/api/admin/users", methods=["GET", "POST"])
    def admin_list_registered_users():
        if not session.get("email"):
            return jsonify({"error": "authentication required."}), 401
        if (session.get("role") or "").lower() not in ("admin", "lecturer"):
            return jsonify({"error": "forbidden."}), 403
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        if request.method == "POST":
            payload = request.get_json(silent=True) or {}
            try:
                result = admin_create_user(active_collection, payload)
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
        return jsonify(result["data"]), result["status"]

    @app.route("/api/health", methods=["GET"])
    @app.route("/api/health/db", methods=["GET"])
    def database_health():
        """Human-friendly JSON; use full path /api/health/db — /api/health is a short alias."""
        ok = manager.check_connection()
        payload: dict = {
            "status": "ok" if ok else "error",
            "mongodb": "reachable" if ok else "unreachable",
            "database": DATABASE_NAME,
            "collection": USERS_COLLECTION,
        }
        if not ok:
            payload["error"] = "database connection unavailable."
        return jsonify(payload), (200 if ok else 503)

    return app
