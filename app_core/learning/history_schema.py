"""
MongoDB JSON schema for learner activity history (BSPMT3-102).

Each document is an append-only event tied to a user. The student dashboard
maps records to ``{ title, detail?, at }`` when served over the API.
"""

from typing import Any, Dict, FrozenSet, List

LEARNING_HISTORY_EVENT_TYPES: FrozenSet[str] = frozenset(
    {
        "module.opened",
        "section.viewed",
        "quiz.submitted",
        "progress.saved",
    }
)

LEARNING_HISTORY_EVENT_TYPE_ENUM: List[str] = sorted(LEARNING_HISTORY_EVENT_TYPES)


def learning_history_validator() -> Dict[str, Any]:
    """Return the ``$jsonSchema`` validator for the ``learning_history`` collection."""
    return {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "userId",
                "userEmail",
                "eventType",
                "title",
                "occurredAt",
                "createdAt",
            ],
            "properties": {
                "_id": {"bsonType": "objectId"},
                "userId": {"bsonType": "objectId"},
                "userEmail": {
                    "bsonType": "string",
                    "maxLength": 254,
                    "pattern": "^.+@.+\\..+$",
                },
                "eventType": {"enum": LEARNING_HISTORY_EVENT_TYPE_ENUM},
                "moduleId": {"bsonType": "string", "minLength": 1, "maxLength": 128},
                "sectionId": {"bsonType": "string", "minLength": 1, "maxLength": 128},
                "title": {"bsonType": "string", "minLength": 1, "maxLength": 256},
                "detail": {"bsonType": "string", "maxLength": 512},
                "metadata": {"bsonType": "object"},
                "occurredAt": {"bsonType": "date"},
                "createdAt": {"bsonType": "date"},
            },
        }
    }
