import unittest
from unittest.mock import MagicMock

from app_core.learning.questions_defaults import (
    BUILTIN_QUESTIONS_BY_MODULE,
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
        coll.count_documents.return_value = 0
        seed_builtin_questions_if_empty(coll, "devops-intro")
        coll.insert_many.assert_called_once()
        inserted = coll.insert_many.call_args[0][0]
        self.assertEqual(len(inserted), len(BUILTIN_QUESTIONS_BY_MODULE["devops-intro"]))

    def test_seed_skips_insert_when_questions_already_exist(self):
        coll = MagicMock()
        coll.count_documents.return_value = 3
        seed_builtin_questions_if_empty(coll, "devops-intro")
        coll.insert_many.assert_not_called()

    def test_seed_returns_quietly_when_count_documents_raises(self):
        coll = MagicMock()
        coll.count_documents.side_effect = RuntimeError("db down")
        seed_builtin_questions_if_empty(coll, "devops-intro")
        coll.insert_many.assert_not_called()

    def test_seed_returns_quietly_when_insert_many_raises(self):
        coll = MagicMock()
        coll.count_documents.return_value = 0
        coll.insert_many.side_effect = RuntimeError("race")
        seed_builtin_questions_if_empty(coll, "devops-intro")


if __name__ == "__main__":
    unittest.main()
