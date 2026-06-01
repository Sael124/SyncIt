import unittest

from app_core.db import LEARNING_HISTORY_COLLECTION
from app_core.learning.history_schema import (
    LEARNING_HISTORY_EVENT_TYPES,
    learning_history_validator,
)


class LearningHistorySchemaTests(unittest.TestCase):
    def test_collection_name(self):
        self.assertEqual(LEARNING_HISTORY_COLLECTION, "learning_history")

    def test_validator_requires_core_fields(self):
        schema = learning_history_validator()["$jsonSchema"]
        required = set(schema["required"])
        self.assertTrue(
            {"userId", "userEmail", "eventType", "title", "occurredAt", "createdAt"}.issubset(required)
        )

    def test_event_type_enum_matches_catalog(self):
        schema = learning_history_validator()["$jsonSchema"]
        enum_values = set(schema["properties"]["eventType"]["enum"])
        self.assertEqual(enum_values, set(LEARNING_HISTORY_EVENT_TYPES))
        self.assertIn("module.opened", enum_values)
        self.assertIn("quiz.submitted", enum_values)


if __name__ == "__main__":
    unittest.main()
