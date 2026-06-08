# Sprint 2 Summary

## Sprint details

- **Sprint:** 2
- **Dates:** 2026-04-20 to 2026-05-03
- **Sprint goal:** Complete the authentication and database foundation, deliver core learning flows (modules, practice, quizzes, progress), and enable admin user management with automated testing in CI.
- **Total user stories:** 15

## Epic status overview

| Epic | Status | Notes |
|------|--------|-------|
| Database Foundation | Done | Schema reorganised; validators, indexes, and seeds stable on Atlas. |
| User Login | Done | Login, logout, session handling, and password reset completed. |
| Learning Modules & Quizzes | Done | Module content, practice checks, quiz submission, and results storage. |
| Learning Progress | Done | Per-student section progress and dashboard aggregates. |
| Admin User Management | Done | List, create, edit, and delete users with role assignment. |
| CI / Integration Testing | Partial | CI pipeline and integration suites in place; expanded in Sprint 3. |

## Delivered in Sprint 2

### 1) Database Foundation (Done)

- Finalised grouped MongoDB layout (`core_*`, `access_roles`, `lms_*` collections).
- Implemented `setup_sincit_db.py` bootstrap with validators, indexes, and seed data.
- Added migration support for legacy collection names (`app_core/db_migrate.py`).
- Exposed `GET /api/health/db` for connectivity and collection verification.

### 2) User Login & Session (Done)

- Completed credential verification and role-based redirect after login.
- Implemented session APIs (`/api/session/login`, `/api/session/me`, `/api/session/logout`).
- Added forgot-password and reset-password flows (`/forgot-password`, `/api/password-reset/*`).
- Enforced Gmail validation and registration field validation on auth forms.

### 3) Learning Modules & Quizzes (Done)

- Seeded built-in learning modules and per-section practice/quiz questions.
- Implemented student module pages and question APIs.
- Added quiz submission, scoring, and results list/detail (`/quiz-results`).
- Stored submissions in `lms_quizzes` with embedded answers.

### 4) Learning Progress (Done)

- Persisted learner position and section completion in `lms_progress`.
- Implemented `GET/POST /api/student/learning-progress` and dashboard progress stats.
- Added resume behaviour on the student home payload.

### 5) Admin User Management (Done)

- Built admin users page and APIs (`GET|POST /api/admin/users`, `PUT|DELETE /api/users/<id>`).
- Enforced RBAC so only staff roles access admin routes.
- Default **student** role assigned on public registration.

### 6) CI & Integration Testing (Partial)

- Added GitHub Actions workflow (build, smoke, unit, integration jobs).
- Introduced Mongo-backed integration tests for auth, RBAC, and modules.
- Entity integrity QA suite started against CI Mongo.

## Partially completed / carried to Sprint 3

### 1) CI / Integration Testing (Partial)

- Smoke coverage expanded sprint-over-sprint; full phased-module and analytics smoke added in Sprint 3.

### 2) Admin Learning Tools (Partial)

- Module list and CRUD delivered; rich module editor and question authoring completed in Sprint 3.

## Risks and dependencies observed

- Atlas network access and `MONGO_URI` configuration blocked some developers during integration testing.
- Quiz and progress rules needed alignment before admin analytics could be trusted.
- Sprint scope required deferring UI polish (theme, depth UI) and advanced features to Sprint 3.

## Next sprint focus (high level)

- Phased learning flow (lesson → practice → quiz) and improved student UX.
- Admin student analytics, module editor, and question authoring.
- Platform polish: dark/light mode, notifications, CI/CD simulation, and AI assistant.
- Expand CI smoke and QA coverage; prepare Azure deployment pipeline.
