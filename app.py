from typing import Any

from flask import Flask, jsonify, request

from db import MongoConnectionManager
from user_service import create_user, delete_user, get_user, update_user


def create_app(users_collection: Any = None, db_manager: Any = None) -> Flask:
    app = Flask(__name__)
    manager = db_manager or MongoConnectionManager()
    owns_manager = users_collection is None and db_manager is None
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

    @app.post("/api/users")
    def create_user_endpoint():
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        result = create_user(active_collection, payload)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.get("/api/users")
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

    @app.put("/api/users/<user_id>")
    def update_user_endpoint(user_id: str):
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        payload = request.get_json(silent=True) or {}
        result = update_user(active_collection, user_id=user_id, payload=payload)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.delete("/api/users/<user_id>")
    def delete_user_endpoint(user_id: str):
        active_collection, error_response = _get_collection_or_error()
        if error_response:
            return error_response
        result = delete_user(active_collection, user_id=user_id)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.get("/api/health/db")
    def database_health():
        if manager.check_connection():
            return jsonify({"status": "ok"}), 200
        return jsonify({"status": "error", "error": "database connection unavailable."}), 503

    @app.teardown_appcontext
    def _close_db_connection(_exception):
        if owns_manager:
            manager.close()

    return app
