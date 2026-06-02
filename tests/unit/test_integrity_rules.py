import unittest

from app_core.integrity_rules import (
    EMAIL_MAX_LEN,
    clip_display_name,
    role_assignment_catalog_error,
)


class FakeRolesCollection:
    def __init__(self, slugs):
        self._slugs = set(slugs)

    def count_documents(self, query, limit=0):
        slug = (query or {}).get("slug")
        return 1 if slug in self._slugs else 0


class IntegrityRulesTests(unittest.TestCase):
    def test_role_catalog_accepts_known_slug(self):
        coll = FakeRolesCollection({"student", "admin"})
        self.assertIsNone(role_assignment_catalog_error(coll, "student"))

    def test_role_catalog_rejects_unknown_slug(self):
        coll = FakeRolesCollection({"student"})
        err = role_assignment_catalog_error(coll, "admin")
        self.assertIsNotNone(err)
        self.assertIn("catalog", err.lower())

    def test_clip_display_name_bound(self):
        long_text = "x" * 500
        clipped = clip_display_name(long_text)
        self.assertEqual(len(clipped), 200)

    def test_email_max_len_constant(self):
        self.assertEqual(EMAIL_MAX_LEN, 254)


if __name__ == "__main__":
    unittest.main()
