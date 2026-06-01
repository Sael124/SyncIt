import hashlib
import unittest

from app_core.user_service import (
    admin_create_user,
    authenticate_user,
    create_user,
    dashboard_path_for_role,
    delete_user,
    enroll_student_in_module,
    get_user,
    hash_password,
    is_student_enrolled_in_module,
    list_registered_users,
    list_recent_modules,
    normalize_role,
    record_recent_module_access,
    student_enrolled_module_ids,
    update_user,
    validate_new_user_payload,
    verify_password,
)
from tests.fake_collection import FakeUsersCollection


class FakeUserRolesCollection:
    def __init__(self):
        self.deleted_queries = []
        self.updated_calls = []

    def delete_many(self, query):
        self.deleted_queries.append(dict(query))

    def update_one(self, query, update, upsert=False):
        self.updated_calls.append(
            {
                "query": dict(query),
                "update_keys": sorted(list(update.keys())),
                "upsert": bool(upsert),
            }
        )

    def reset(self):
        self.deleted_queries = []
        self.updated_calls = []


def _new_user_payload(**overrides):
    base = {
        "userName": "danacohen",
        "email": "dana@example.com",
        "password": "MySecret123",
    }
    base.update(overrides)
    return base


class UserServiceTests(unittest.TestCase):
    def setUp(self):
        self.users_collection = FakeUsersCollection()

    def test_create_user_hashes_password_and_sets_default_student_role(self):
        result = create_user(self.users_collection, _new_user_payload())

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 201)
        self.assertIn("id", result["data"])
        self.assertEqual(result["data"]["role"], "student")
        self.assertEqual(result["data"]["userName"], "danacohen")
        self.assertTrue(verify_password(result["data"]["passwordHash"], "MySecret123"))
        self.assertNotEqual(result["data"]["passwordHash"], "MySecret123")

    def test_create_user_accepts_legacy_name_field_without_storing_it(self):
        """Register flow uses userName only; optional legacy `name` must not add a second stored name."""
        result = create_user(
            self.users_collection,
            {
                "name": "Dana NameOnly",
                "userName": "dananameonly",
                "email": "dana-name@example.com",
                "password": "MySecret123",
            },
        )
        self.assertTrue(result["ok"])
        self.assertNotIn("fullName", result["data"])
        self.assertEqual(result["data"]["userName"], "dananameonly")

    def test_create_user_rejects_missing_username(self):
        result = create_user(
            self.users_collection,
            {
                "email": "only@example.com",
                "password": "MySecret123",
            },
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)
        self.assertEqual(result["error"], "username is required.")

    def test_create_user_allows_short_legacy_name_when_user_name_valid(self):
        """Display name is not persisted; username rules apply."""
        result = create_user(
            self.users_collection,
            {
                "name": "X",
                "userName": "validuser",
                "email": "shortname@example.com",
                "password": "MySecret123",
            },
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["userName"], "validuser")

    def test_create_user_rejects_missing_email(self):
        result = create_user(
            self.users_collection,
            {"userName": "danauser", "password": "MySecret123"},
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "email is required.")

    def test_create_user_returns_duplicate_email_error(self):
        payload = _new_user_payload()
        create_user(self.users_collection, payload)
        result = create_user(self.users_collection, payload)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 409)
        self.assertEqual(result["error"], "This email is already registered.")

    def test_create_user_returns_duplicate_username_error(self):
        create_user(
            self.users_collection,
            _new_user_payload(email="a@example.com", userName="sameuser"),
        )
        result = create_user(
            self.users_collection,
            _new_user_payload(email="b@example.com", userName="sameuser"),
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 409)
        self.assertEqual(result["error"], "This email is already registered.")

    def test_get_user_by_email_returns_saved_data(self):
        created = create_user(
            self.users_collection,
            _new_user_payload(userName="noalevi", email="noa@example.com"),
        )

        fetched = get_user(
            self.users_collection,
            user_id=None,
            email=created["data"]["email"],
        )

        self.assertTrue(fetched["ok"])
        self.assertIn("id", fetched["data"])
        self.assertEqual(fetched["data"]["email"], "noa@example.com")
        self.assertEqual(fetched["data"]["userName"], "noalevi")
        self.assertEqual(fetched["data"]["role"], "student")

    def test_update_user_updates_role_and_username(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="yuvallevi", email="yuval@example.com"),
        )
        uid = self.users_collection.id_for_email("yuval@example.com")

        result = update_user(
            self.users_collection,
            user_id=uid,
            payload={"userName": "yuval_l", "role": "admin"},
        )

        self.assertTrue(result["ok"])
        self.assertIn("id", result["data"])
        self.assertEqual(result["data"]["userName"], "yuval_l")
        self.assertEqual(result["data"]["role"], "admin")

    def test_create_user_ignores_client_supplied_role(self):
        result = create_user(
            self.users_collection,
            _new_user_payload(role="admin"),
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["role"], "student")

    def test_create_user_public_signup_always_student_even_if_lecturer_requested(self):
        result = create_user(
            self.users_collection,
            _new_user_payload(email="lec@example.com", userName="lecuser", accountType="lecturer"),
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["role"], "student")

    def test_update_user_rejects_unknown_role(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="rolebad", email="rolebad@example.com"),
        )
        uid = self.users_collection.id_for_email("rolebad@example.com")
        result = update_user(self.users_collection, user_id=uid, payload={"role": "superuser"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)
        self.assertEqual(result["error"], "role must be admin or student.")

    def test_legacy_user_role_is_normalized_to_student(self):
        self.users_collection.insert_one(
            {
                "userName": "legacyuser",
                "email": "legacyuser@example.com",
                "passwordHash": hash_password("LegacyUser123"),
                "role": "user",
            }
        )
        auth = authenticate_user(
            self.users_collection,
            {"email": "legacyuser@example.com", "password": "LegacyUser123"},
        )
        self.assertTrue(auth["ok"])
        self.assertEqual(auth["data"]["role"], "student")

        listed = list_registered_users(self.users_collection)
        self.assertTrue(listed["ok"])
        self.assertEqual(listed["data"]["users"][0]["role"], "student")

    def test_update_user_can_set_student_role(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="studset", email="studset@example.com"),
        )
        uid = self.users_collection.id_for_email("studset@example.com")
        update_user(self.users_collection, user_id=uid, payload={"role": "admin"})
        result = update_user(self.users_collection, user_id=uid, payload={"role": "student"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["role"], "student")

    def test_authenticate_user_returns_role_and_redirect(self):
        create_user(self.users_collection, _new_user_payload(email="auth@example.com", userName="authuser"))
        result = authenticate_user(
            self.users_collection,
            {"email": "auth@example.com", "password": "MySecret123"},
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["role"], "student")
        self.assertEqual(result["data"]["redirect"], "/dashboard/student")
        self.assertIn("id", result["data"])
        self.assertEqual(len(result["data"]["id"]), 24)

    def test_authenticate_lecturer_is_normalized_to_admin(self):
        from app_core.user_service import hash_password

        self.users_collection.insert_one(
            {
                "userName": "lecauthuser",
                "email": "lecauth@example.com",
                "passwordHash": hash_password("MySecret123"),
                "role": "lecturer",
            }
        )
        result = authenticate_user(
            self.users_collection,
            {"email": "lecauth@example.com", "password": "MySecret123"},
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["role"], "admin")
        self.assertEqual(result["data"]["redirect"], "/dashboard/admin")

    def test_list_registered_users_returns_safe_fields(self):
        create_user(self.users_collection, _new_user_payload(email="one@example.com", userName="oneuser"))
        create_user(
            self.users_collection,
            _new_user_payload(email="two@example.com", userName="twouser"),
        )
        result = list_registered_users(self.users_collection)
        self.assertTrue(result["ok"])
        users = result["data"]["users"]
        summary = result["data"]["summary"]
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["admins"], 0)
        self.assertEqual(summary["students"], 2)
        self.assertEqual(len(users), 2)
        for u in users:
            self.assertIn("id", u)
            self.assertIn("email", u)
            self.assertIn("userName", u)
            self.assertIn("role", u)
            self.assertNotIn("passwordHash", u)

    def test_list_registered_users_summary_admins_and_students(self):
        self.users_collection.insert_one(
            {
                "userName": "staffu",
                "email": "staff@example.com",
                "passwordHash": hash_password("x"),
                "role": "lecturer",
            }
        )
        create_user(self.users_collection, _new_user_payload(email="stu@example.com", userName="stuu"))
        result = list_registered_users(self.users_collection)
        self.assertTrue(result["ok"])
        s = result["data"]["summary"]
        self.assertEqual(s["total"], 2)
        self.assertEqual(s["admins"], 1)
        self.assertEqual(s["students"], 1)

    def test_list_registered_users_orders_current_user_then_admins_then_students(self):
        self.users_collection.insert_one(
            {
                "userName": "studentb",
                "email": "student-b@example.com",
                "passwordHash": hash_password("x"),
                "role": "student",
            }
        )
        self.users_collection.insert_one(
            {
                "userName": "staffb",
                "email": "staff-b@example.com",
                "passwordHash": hash_password("x"),
                "role": "admin",
            }
        )
        self.users_collection.insert_one(
            {
                "userName": "current",
                "email": "current@example.com",
                "passwordHash": hash_password("x"),
                "role": "admin",
            }
        )
        self.users_collection.insert_one(
            {
                "userName": "studenta",
                "email": "student-a@example.com",
                "passwordHash": hash_password("x"),
                "role": "student",
            }
        )

        result = list_registered_users(self.users_collection, current_email="current@example.com")

        self.assertTrue(result["ok"])
        self.assertEqual(
            [u["email"] for u in result["data"]["users"]],
            [
                "current@example.com",
                "staff-b@example.com",
                "student-a@example.com",
                "student-b@example.com",
            ],
        )

    def test_admin_create_user(self):
        user_roles = FakeUserRolesCollection()
        result = admin_create_user(
            self.users_collection,
            {
                "email": "staff@example.com",
                "name": "Staff Member",
                "role": "lecturer",
                "password": "StaffPass123",
            },
            user_roles_collection=user_roles,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 201)
        self.assertIn("id", result["data"])
        self.assertEqual(result["data"]["email"], "staff@example.com")
        self.assertEqual(result["data"]["role"], "admin")
        self.assertEqual(len(user_roles.updated_calls), 1)
        self.assertTrue(user_roles.updated_calls[0]["upsert"])

    def test_admin_create_rejects_missing_role(self):
        result = admin_create_user(
            self.users_collection,
            {
                "email": "norole@example.com",
                "name": "No Role",
                "password": "StaffPass123",
            },
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "role is required.")

    def test_update_user_changes_email(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="emailch", email="oldmail@example.com"),
        )
        uid = self.users_collection.id_for_email("oldmail@example.com")
        result = update_user(
            self.users_collection,
            user_id=uid,
            payload={"email": "newmail@example.com"},
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["email"], "newmail@example.com")

    def test_create_user_syncs_user_roles_mapping_when_collection_provided(self):
        user_roles = FakeUserRolesCollection()
        result = create_user(
            self.users_collection,
            _new_user_payload(email="mapcreate@example.com", userName="mapcreate"),
            user_roles_collection=user_roles,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["role"], "student")
        self.assertEqual(len(user_roles.updated_calls), 1)
        self.assertTrue(user_roles.updated_calls[0]["upsert"])

    def test_delete_user_cleans_user_roles_mapping_when_collection_provided(self):
        user_roles = FakeUserRolesCollection()
        created = create_user(
            self.users_collection,
            _new_user_payload(email="mapdelete@example.com", userName="mapdelete"),
            user_roles_collection=user_roles,
        )
        self.assertTrue(created["ok"])
        user_id = created["data"]["id"]
        user_roles.reset()

        deleted = delete_user(
            self.users_collection,
            user_id,
            user_roles_collection=user_roles,
        )
        self.assertTrue(deleted["ok"])
        self.assertEqual(len(user_roles.deleted_queries), 1)

    def test_update_user_rejects_duplicate_email(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="firstem", email="firstem@example.com"),
        )
        create_user(
            self.users_collection,
            _new_user_payload(userName="secondem", email="secondem@example.com"),
        )
        uid = self.users_collection.id_for_email("secondem@example.com")
        result = update_user(
            self.users_collection,
            user_id=uid,
            payload={"email": "firstem@example.com"},
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 409)

    def test_update_user_rejects_duplicate_username(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="keepname", email="keepname@example.com"),
        )
        create_user(
            self.users_collection,
            _new_user_payload(userName="othernm", email="othernm@example.com"),
        )
        uid = self.users_collection.id_for_email("othernm@example.com")
        result = update_user(
            self.users_collection,
            user_id=uid,
            payload={"userName": "keepname"},
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 409)

    def test_authenticate_user_rejects_wrong_password(self):
        create_user(self.users_collection, _new_user_payload(email="badpw@example.com", userName="badpwuser"))
        result = authenticate_user(
            self.users_collection,
            {"email": "badpw@example.com", "password": "WrongPass99"},
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 401)

    def test_authenticate_accepts_legacy_sha256_stored_hash(self):
        """Existing DB rows may still use SHA-256 hex; login must keep working."""
        self.users_collection.insert_one(
            {
                "userName": "legacylogin",
                "email": "legacylogin@example.com",
                "passwordHash": hashlib.sha256("LegacyPass123".encode("utf-8")).hexdigest(),
                "role": "student",
            }
        )
        result = authenticate_user(
            self.users_collection,
            {"email": "legacylogin@example.com", "password": "LegacyPass123"},
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["email"], "legacylogin@example.com")

    def test_delete_user_removes_record(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="galbar", email="gal@example.com"),
        )
        uid = self.users_collection.id_for_email("gal@example.com")

        deleted = delete_user(self.users_collection, uid)
        self.assertTrue(deleted["ok"])
        self.assertEqual(deleted["data"], {"deleted": True})

        fetched = get_user(self.users_collection, user_id=uid, email=None)
        self.assertFalse(fetched["ok"])
        self.assertEqual(fetched["status"], 404)

    def test_get_user_requires_id_or_email(self):
        result = get_user(self.users_collection, None, None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)

    def test_get_user_rejects_invalid_object_id(self):
        result = get_user(self.users_collection, "not-a-valid-id", None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)

    def test_get_user_by_email_returns_serialized_user(self):
        create_user(self.users_collection, _new_user_payload(email="lookup@example.com", userName="lookupu"))
        result = get_user(self.users_collection, None, "lookup@example.com")
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["email"], "lookup@example.com")

    def test_validate_new_user_payload_short_password(self):
        err = validate_new_user_payload(
            {"userName": "shortpw", "email": "shortpw@example.com", "password": "short"},
        )
        self.assertIsNotNone(err)
        self.assertIn("8", err)

    def test_validate_new_user_payload_invalid_email(self):
        err = validate_new_user_payload(
            {"userName": "badmail", "email": "not-an-email", "password": "GoodPass12"},
        )
        self.assertIsNotNone(err)

    def test_normalize_role_empty_string_uses_fallback(self):
        self.assertEqual(normalize_role("", fallback="student"), "student")

    def test_dashboard_path_for_admin_and_student(self):
        self.assertEqual(dashboard_path_for_role("admin"), "/dashboard/admin")
        self.assertEqual(dashboard_path_for_role("student"), "/dashboard/student")

    def test_update_user_changes_password_and_login_works(self):
        create_user(
            self.users_collection,
            _new_user_payload(email="pwrot@example.com", userName="pwrotu"),
        )
        uid = self.users_collection.id_for_email("pwrot@example.com")
        upd = update_user(
            self.users_collection,
            uid,
            payload={"password": "RotatedPass999"},
        )
        self.assertTrue(upd["ok"])
        auth_old = authenticate_user(
            self.users_collection,
            {"email": "pwrot@example.com", "password": "MySecret123"},
        )
        self.assertFalse(auth_old["ok"])
        auth_new = authenticate_user(
            self.users_collection,
            {"email": "pwrot@example.com", "password": "RotatedPass999"},
        )
        self.assertTrue(auth_new["ok"])

    def test_record_recent_module_access_stores_newest_first(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="recentstu", email="recentstu@example.com"),
        )
        r1 = record_recent_module_access(
            self.users_collection,
            user_email="recentstu@example.com",
            module_id="devops-intro",
            module_title="DevOps fundamentals",
            module_href="/learn/devops-intro",
        )
        self.assertTrue(r1["ok"])
        r2 = record_recent_module_access(
            self.users_collection,
            user_email="recentstu@example.com",
            module_id="git-collab",
            module_title="Git collaboration",
            module_href="/learn/git-collab",
        )
        self.assertTrue(r2["ok"])
        user = self.users_collection.find_one({"email": "recentstu@example.com"}) or {}
        recent = user.get("recentModules") or []
        self.assertEqual(len(recent), 2)
        self.assertEqual(recent[0]["moduleId"], "git-collab")
        self.assertEqual(recent[1]["moduleId"], "devops-intro")

    def test_record_recent_module_access_dedupes_and_limits(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="recentcap", email="recentcap@example.com"),
        )
        for idx in range(7):
            module_id = f"module-{idx}"
            record_recent_module_access(
                self.users_collection,
                user_email="recentcap@example.com",
                module_id=module_id,
                module_title=f"Module {idx}",
                module_href=f"/learn/{module_id}",
            )
        # Re-open a previous module; it should move to front and stay unique.
        record_recent_module_access(
            self.users_collection,
            user_email="recentcap@example.com",
            module_id="module-3",
            module_title="Module 3",
            module_href="/learn/module-3",
        )
        user = self.users_collection.find_one({"email": "recentcap@example.com"}) or {}
        recent = user.get("recentModules") or []
        self.assertEqual(len(recent), 5)
        self.assertEqual(recent[0]["moduleId"], "module-3")
        self.assertEqual(sum(1 for row in recent if row.get("moduleId") == "module-3"), 1)

    def test_list_recent_modules_returns_serialized_payload(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="recentlist", email="recentlist@example.com"),
        )
        record_recent_module_access(
            self.users_collection,
            user_email="recentlist@example.com",
            module_id="devops-intro",
            module_title="DevOps fundamentals",
            module_href="/learn/devops-intro",
        )
        result = list_recent_modules(self.users_collection, user_email="recentlist@example.com")
        self.assertTrue(result["ok"])
        rows = result["data"]["recentModules"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["moduleId"], "devops-intro")
        self.assertTrue(rows[0]["accessedAt"].endswith("Z"))

    def test_enroll_student_in_module_adds_module_id(self):
        create_user(
            self.users_collection,
            _new_user_payload(userName="enrollme", email="enrollme@example.com"),
        )
        user = self.users_collection.find_one({"email": "enrollme@example.com"}) or {}
        self.assertEqual(student_enrolled_module_ids(user), set())

        result = enroll_student_in_module(
            self.users_collection,
            user_email="enrollme@example.com",
            module_id="devops-intro",
        )
        self.assertTrue(result["ok"])
        user = self.users_collection.find_one({"email": "enrollme@example.com"}) or {}
        self.assertTrue(is_student_enrolled_in_module(user, "devops-intro"))
        self.assertIn("devops-intro", result["data"]["enrolledModules"])

    def test_legacy_user_without_enrolled_modules_has_empty_catalog(self):
        self.users_collection.insert_one(
            {
                "userName": "legacy",
                "email": "legacy@example.com",
                "passwordHash": hash_password("StrongPass123"),
                "role": "student",
            }
        )
        user = self.users_collection.find_one({"email": "legacy@example.com"}) or {}
        self.assertEqual(student_enrolled_module_ids(user), set())
        self.assertFalse(is_student_enrolled_in_module(user, "devops-intro"))


if __name__ == "__main__":
    unittest.main()
