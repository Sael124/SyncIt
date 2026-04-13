import os
from typing import Any

from flask import Flask, jsonify, request
from pymongo import MongoClient

from user_service import create_user, get_user

DATABASE_NAME = "SincIt"
USERS_COLLECTION = "users"


def _get_users_collection() -> Any:
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(mongo_uri)
    return client[DATABASE_NAME][USERS_COLLECTION]


def create_app(users_collection: Any = None) -> Flask:
    app = Flask(__name__)
    collection = users_collection or _get_users_collection()

    @app.post("/api/users")
    def create_user_endpoint():
        payload = request.get_json(silent=True) or {}
        result = create_user(collection, payload)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    @app.get("/api/users")
    def get_user_endpoint():
        email = request.args.get("email")
        user_id = request.args.get("user_id")
        result = get_user(collection, user_id=user_id, email=email)
        if not result["ok"]:
            return jsonify({"error": result["error"]}), result["status"]
        return jsonify(result["data"]), result["status"]

    return app
