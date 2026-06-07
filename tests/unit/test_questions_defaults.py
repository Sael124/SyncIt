import unittest
from unittest.mock import MagicMock

from app_core.learning.questions_defaults import (
    BUILTIN_QUESTIONS_BY_MODULE,
    ensure_builtin_questions,
    seed_builtin_questions_if_empty,
)


class QuestionsDefaultsTests(unittest.TestCase):
    def test_seed_skips_when_module_not_in_builtin_map(self):
        coll = MagicMock()
        seed_builtin_questions_if_empty(coll, "unknown-module")
        coll.count_documents.assert_not_called()

    def test_seed_skips_when_module_id_blank(self):
        coll = MagicMock()
        seed_builtin_questions_if_empty(coll, "   ")
        coll.count_documents.assert_not_called()

    def test_seed_inserts_when_collection_empty(self):
        coll = MagicMock()
        coll.find.return_value = []
        seed_builtin_questions_if_empty(coll, "devops-intro")
        coll.insert_many.assert_called_once()
        inserted = coll.insert_many.call_args[0][0]
        self.assertEqual(len(inserted), len(BUILTIN_QUESTIONS_BY_MODULE["devops-intro"]))

    def test_seed_skips_insert_when_all_builtin_questions_exist(self):
        coll = MagicMock()
        coll.find.return_value = [dict(doc) for doc in BUILTIN_QUESTIONS_BY_MODULE["devops-intro"]]
        seed_builtin_questions_if_empty(coll, "devops-intro")
        coll.insert_many.assert_not_called()

    def test_ensure_backfills_missing_builtin_questions(self):
        coll = MagicMock()
        templates = BUILTIN_QUESTIONS_BY_MODULE["devops-intro"]
        coll.find.return_value = [templates[0]]
        ensure_builtin_questions(coll, "devops-intro")
        coll.insert_many.assert_called_once()
        inserted = coll.insert_many.call_args[0][0]
        self.assertEqual(len(inserted), len(templates) - 1)

    def test_seed_returns_quietly_when_count_documents_raises(self):
        coll = MagicMock()
        coll.find.side_effect = RuntimeError("db down")
        seed_builtin_questions_if_empty(coll, "devops-intro")
        coll.insert_many.assert_not_called()

    def test_seed_returns_quietly_when_insert_many_raises(self):
        coll = MagicMock()
        coll.find.return_value = []
        coll.insert_many.side_effect = RuntimeError("race")
        seed_builtin_questions_if_empty(coll, "devops-intro")


if __name__ == "__main__":
    unittest.main()
