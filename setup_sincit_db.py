import os

from pymongo import ASCENDING, MongoClient

from user_service import hash_password

from learning_questions_defaults import BUILTIN_QUESTIONS_BY_MODULE

from db import (
    DATABASE_NAME,
    LEARNING_MODULES_COLLECTION,
    LEARNING_QUESTION_ATTEMPTS_COLLECTION,
    LEARNING_QUESTIONS_COLLECTION,
    LEARNING_QUIZ_RESULTS_COLLECTION,
    USERS_COLLECTION,
)
from learning_modules_defaults import BUILTIN_LEARNING_MODULES

DEFAULT_ADMIN_EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@sincit.local")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "ChangeMe123!")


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
            "passwordHash": hash_password(DEFAULT_ADMIN_PASSWORD),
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
                "role": {"enum": ["admin", "student"]},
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

    learning_modules_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "moduleId",
                "title",
                "description",
                "status",
                "order",
                "isPublished",
                "sections",
            ],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "title": {"bsonType": "string", "minLength": 1},
                "description": {"bsonType": "string", "minLength": 1},
                "status": {"enum": ["active", "soon", "draft", "archived"]},
                "order": {"bsonType": "int"},
                "isPublished": {"bsonType": "bool"},
                "updatedBy": {"bsonType": "string"},
                "updatedAt": {"bsonType": "date"},
                "sections": {
                    "bsonType": "array",
                    "minItems": 1,
                    "items": {
                        "bsonType": "object",
                        "required": ["sectionId", "title", "content", "order"],
                        "properties": {
                            "sectionId": {"bsonType": "string", "minLength": 1},
                            "title": {"bsonType": "string", "minLength": 1},
                            "content": {"bsonType": "string", "minLength": 1},
                            "order": {"bsonType": "int"},
                            "updatedBy": {"bsonType": "string"},
                            "updatedAt": {"bsonType": "date"},
                        },
                    },
                },
            },
        }
    }

    if LEARNING_MODULES_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_MODULES_COLLECTION,
                "validator": learning_modules_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_MODULES_COLLECTION, validator=learning_modules_validator)

    questions_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["moduleId", "prompt", "type", "options", "correctOptionId"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "order": {"bsonType": "int"},
                "prompt": {"bsonType": "string", "minLength": 1},
                "type": {"enum": ["single_choice"]},
                "options": {
                    "bsonType": "array",
                    "minItems": 2,
                    "items": {
                        "bsonType": "object",
                        "required": ["id", "label"],
                        "properties": {
                            "id": {"bsonType": "string", "minLength": 1},
                            "label": {"bsonType": "string", "minLength": 1},
                        },
                    },
                },
                "correctOptionId": {"bsonType": "string", "minLength": 1},
                "feedbackCorrect": {"bsonType": "string"},
                "feedbackIncorrect": {"bsonType": "string"},
            },
        }
    }

    if LEARNING_QUESTIONS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_QUESTIONS_COLLECTION,
                "validator": questions_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_QUESTIONS_COLLECTION, validator=questions_validator)

    attempts_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["userEmail", "moduleId", "questionId", "selectedOptionId", "correct", "submittedAt"],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userEmail": {"bsonType": "string", "minLength": 3},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "questionId": {"bsonType": "objectId"},
                "selectedOptionId": {"bsonType": "string"},
                "correct": {"bsonType": "bool"},
                "submittedAt": {"bsonType": "date"},
                "quizSubmissionId": {"bsonType": "objectId"},
            },
        }
    }

    quiz_results_validator = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "userEmail",
                "moduleId",
                "submittedAt",
                "graded",
                "correct",
                "incorrect",
                "scorePercent",
                "totalInModule",
                "answerCount",
            ],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userEmail": {"bsonType": "string", "minLength": 3},
                "moduleId": {"bsonType": "string", "minLength": 1},
                "submittedAt": {"bsonType": "date"},
                "graded": {"bsonType": "int", "minimum": 0},
                "correct": {"bsonType": "int", "minimum": 0},
                "incorrect": {"bsonType": "int", "minimum": 0},
                "scorePercent": {"bsonType": "int", "minimum": 0, "maximum": 100},
                "totalInModule": {"bsonType": "int", "minimum": 0},
                "answerCount": {"bsonType": "int", "minimum": 0},
            },
        }
    }

    if LEARNING_QUESTION_ATTEMPTS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_QUESTION_ATTEMPTS_COLLECTION,
                "validator": attempts_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_QUESTION_ATTEMPTS_COLLECTION, validator=attempts_validator)

    if LEARNING_QUIZ_RESULTS_COLLECTION in db.list_collection_names():
        db.command(
            {
                "collMod": LEARNING_QUIZ_RESULTS_COLLECTION,
                "validator": quiz_results_validator,
                "validationLevel": "strict",
                "validationAction": "error",
            }
        )
    else:
        db.create_collection(LEARNING_QUIZ_RESULTS_COLLECTION, validator=quiz_results_validator)

    db[LEARNING_QUESTIONS_COLLECTION].create_index([("moduleId", ASCENDING), ("order", ASCENDING)])
    db[LEARNING_MODULES_COLLECTION].create_index([("moduleId", ASCENDING)], unique=True)
    db[LEARNING_MODULES_COLLECTION].create_index([("order", ASCENDING), ("moduleId", ASCENDING)])
    db[LEARNING_MODULES_COLLECTION].create_index([("isPublished", ASCENDING), ("order", ASCENDING)])
    db[LEARNING_QUESTION_ATTEMPTS_COLLECTION].create_index(
        [("userEmail", ASCENDING), ("moduleId", ASCENDING), ("submittedAt", ASCENDING)]
    )
    db[LEARNING_QUESTION_ATTEMPTS_COLLECTION].create_index([("quizSubmissionId", ASCENDING)])
    db[LEARNING_QUIZ_RESULTS_COLLECTION].create_index(
        [("userEmail", ASCENDING), ("moduleId", ASCENDING), ("submittedAt", ASCENDING)]
    )

    qcoll = db[LEARNING_QUESTIONS_COLLECTION]
    _devops_seed = BUILTIN_QUESTIONS_BY_MODULE.get("devops-intro") or []
    if _devops_seed and qcoll.count_documents({"moduleId": "devops-intro"}) == 0:
        qcoll.insert_many([dict(row) for row in _devops_seed])
        print("[OK] Seeded sample questions for module 'devops-intro'.")

    mcoll = db[LEARNING_MODULES_COLLECTION]
    for module in BUILTIN_LEARNING_MODULES:
        module_id = module.get("moduleId")
        if not module_id:
            continue
        if mcoll.count_documents({"moduleId": module_id}) == 0:
            mcoll.insert_one(dict(module))
            print(f"[OK] Seeded learning module '{module_id}'.")

    print(f"\nDatabase '{DATABASE_NAME}' is ready.")
    client.close()


if __name__ == "__main__":
    main()
