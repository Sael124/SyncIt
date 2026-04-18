import os
from hashlib import sha256

from pymongo import ASCENDING, MongoClient
DATABASE_NAME = "SincIt"
USERS_COLLECTION = "users"

DEFAULT_ADMIN_EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@sincit.local")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "ChangeMe123!")


def _hash_password(password: str) -> str:
    return sha256(password.encode("utf-8")).hexdigest()


def _ensure_initial_admin(db) -> None:
    """Create the first admin user only if no admin exists."""
    users = db[USERS_COLLECTION]
    existing_admin = users.find_one({"role": "admin"})
    if existing_admin:
        print("[OK] Initial admin already exists.")
        return

    users.insert_one(
        {
            "userName": "admin",
            "email": DEFAULT_ADMIN_EMAIL,
            "passwordHash": _hash_password(DEFAULT_ADMIN_PASSWORD),
            "role": "admin",
        }
    )
    print(f"[OK] Inserted initial admin '{DEFAULT_ADMIN_EMAIL}'.")


def main() -> None:
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(mongo_uri)
    db = client[DATABASE_NAME]

    users_schema_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["email", "passwordHash", "role", "userName"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userName": {"bsonType": "string", "minLength": 2},
                "email": {"bsonType": "string", "pattern": "^.+@.+\\..+$"},
                "passwordHash": {"bsonType": "string", "minLength": 8},
                "role": {"enum": ["admin", "user", "student", "lecturer"]},
            },
        }
    }

    db.command(
        {
            "collMod": USERS_COLLECTION,
            "validator": users_schema_validator,
            "validationLevel": "strict",
            "validationAction": "error",
        }
    ) if USERS_COLLECTION in db.list_collection_names() else db.create_collection(
        USERS_COLLECTION, validator=users_schema_validator
    )

    db[USERS_COLLECTION].create_index([("email", ASCENDING)], unique=True)
    db[USERS_COLLECTION].create_index([("userName", ASCENDING)], unique=True, sparse=True)

    _ensure_initial_admin(db)

    print(f"\nDatabase '{DATABASE_NAME}' is ready.")
    client.close()


if __name__ == "__main__":
    main()
