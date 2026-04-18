import logging
from typing import Any

from flask import Flask, current_app, jsonify, make_response, render_template, request

from db import DATABASE_NAME, USERS_COLLECTION, MongoConnectionManager
from user_service import create_user, delete_user, get_user, update_user

logger = logging.getLogger(__name__)


def create_app(users_collection: Any = None, db_manager: Any = None) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.url_map.strict_slashes = False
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

    @app.route("/", methods=["GET"])
    def index():
        return _html_no_cache("home.html")

    def _register_form():
        return _html_no_cache("register.html")

    app.add_url_rule("/join", view_func=_register_form, methods=["GET"], endpoint="join_page")
    app.add_url_rule("/register", view_func=_register_form, methods=["GET"], endpoint="register_page")
    app.add_url_rule("/signup", view_func=_register_form, methods=["GET"], endpoint="signup_page")

    @app.route("/welcome", methods=["GET"])
    def welcome_page():
        return _html_no_cache("welcome.html")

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
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        result = update_user(active_collection, user_id=user_id, payload=payload)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.route("/api/users/<user_id>", methods=["DELETE"])
    def delete_user_endpoint(user_id: str):
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        result = delete_user(active_collection, user_id=user_id)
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
