# File Map by Feature

This guide groups files by what part of the app they support.

## Canonical Folder Layout (organized paths)

- `app_core/` - core backend domain modules.
- `app_core/learning/` - learning modules and quiz domain modules.
- Legacy root module files were removed after migration.

## 1) App Entrypoints and Wiring

- `main.py` - local dev startup (prints URLs, probes DB, runs Flask app).
- `wsgi.py` - production/server entrypoint (`application` alias for WSGI hosts).
- `app.py` - central Flask app factory (`create_app`), routes, session handling, RBAC checks, and API wiring.

## 2) Authentication and Session (Login/Logout/Register)

- `app.py` - login, logout, registration, session cookie behavior, `/api/session/*`, role resolution.
- `app_core/user_service.py` - user CRUD/service logic used by API routes.
- `app_core/integrity_rules.py` - organized validation/rules path.
- `app_core/system_entities.py` - organized profile/audit helper module path.

## 3) Roles and Permissions (RBAC)

- `app_core/db.py` - collection names and Mongo manager methods for `roles`, `user_roles`, `role_permissions`.
- `setup_sincit_db.py` - creates validators/indexes and seeds RBAC collections.
- `app_core/user_service.py` - organized service path for role mapping sync.
- `app.py` - role lookup, permission checks, and admin-only route guards.
- `docs/ROLES_AND_PERMISSIONS.md` - RBAC design/reference notes.

## 4) Learning Modules and Quiz Features

- `app_core/learning/modules_defaults.py` - organized module seed content path.
- `app_core/learning/modules_service.py` - organized module service path.
- `app_core/learning/questions_defaults.py` - organized question seed content path.
- `app_core/learning/questions_service.py` - organized quiz service path.
- `app_core/learning/questions_service.py` - quiz question retrieval, submission scoring, and quiz results helpers.
- `app_core/learning/progress_service.py` - learner resume: save/load last `moduleId` + `sectionId` in `learning_progress`.
- `app.py` - student module APIs/pages, quiz APIs/pages.

## 5) Database/Infrastructure

- `app_core/db.py` - `MongoConnectionManager` (connect/retry/ping/close) and collection accessors.
- `setup_sincit_db.py` - DB bootstrap script (collections, validators, seeds).
- `app.py` - `/api/health` and `/api/health/db` health endpoints.

## 6) Frontend Assets

- `templates/` - HTML templates (login, dashboards, quiz pages, etc.).
- `static/` - CSS/JS/static assets.

## 7) Tests

Layout:

- `tests/unit/` — unit tests (no real Mongo requirement for most suites).
- `tests/integration/` — `test_*_integration.py` suites (real MongoDB).
- `tests/qa/` — Mongo-backed or longer-running QA checks (entity integrity, module/quiz QA).
- `tests/fake_collection.py` — shared in-memory fake collections for unit tests.

### Unit tests (`tests/unit/`)

- `test_api.py` - API behavior using fake/in-memory dependencies.
- `test_user_service.py` - unit tests for user service operations.
- `test_learning_questions.py` - unit/API-level quiz endpoint behavior with test doubles.
- `test_learning_modules_service.py` - unit tests for module service helpers and updates.
- `test_learning_progress.py` - resume / `learning_progress` API and service tests.
- `test_db.py` - unit tests for Mongo connection manager retry/getter behavior.
- `test_system_entities.py` - profile/audit helper tests.
- `test_integrity_rules.py` - validation/helper rule tests.
- `test_entrypoints.py` - `main.py` and `wsgi.py` entrypoint sanity checks.
- `tests/unit/test_questions_defaults.py` - built-in question seeding helpers.

### Integration tests (`tests/integration/`)

- `test_auth_session_integration.py`
- `test_permissions_integration.py`
- `test_rbac_api_integration.py`
- `test_rbac_schema_integration.py`
- `test_modules_integration.py`

### QA tests (`tests/qa/`)

- `test_entity_integrity_qa.py`
- `test_dynamic_modules_qa.py`
- `test_quiz_score_qa.py`

## 8) CI and Project Metadata

- `.github/workflows/ci.yml` - pipeline for build, smoke, unit, integration, package, and timing summary.
- `requirements.txt` - runtime/test dependencies.
- `README.md` - project setup and usage.
- `docs/SPRINT_1_SUMMARY.md` - sprint summary notes.

