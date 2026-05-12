# BS-PMC-26-Team3

## MongoDB setup (`SincIt`)

1. Install dependencies:
   - `pip install -r requirements.txt` (includes `pymongo`)
2. Optional: set custom Mongo URI:
   - PowerShell: `$env:MONGO_URI="mongodb://localhost:27017"`
3. Optional: set database name (defaults to `SincIt`):
   - PowerShell: `$env:DATABASE_NAME="SincIt"`
4. Run the bootstrap script:
   - `python setup_sincit_db.py`

The script creates/updates the `SincIt` database (name from `DATABASE_NAME`) with:

- **Core collections:** `users` (with validators and indexes), `user_profiles`, `audit_logs`
- **RBAC:** `roles`, `permissions`, `user_roles`, `role_permissions` (seeded with built-in roles/permissions and mappings)
- **Learning:** `learning_modules`, `learning_questions`, `learning_question_attempts`, `learning_quiz_results`, `learning_progress` (seeded with built-in modules and sample questions where applicable)

It also seeds a default **admin** account (override with `DEFAULT_ADMIN_EMAIL` / `DEFAULT_ADMIN_PASSWORD`).

User documents use `userName`, `email`, `passwordHash`, and `role` (`admin` or `student`; legacy `user` → `student`, legacy `lecturer` → `admin` at runtime). For a file-level map of features to modules, see **[docs/FILE_MAP.md](docs/FILE_MAP.md)**.

## Roles and permissions

See **[docs/ROLES_AND_PERMISSIONS.md](docs/ROLES_AND_PERMISSIONS.md)** for the defined roles (`student`, `admin`) and what each role can do in the UI and API.

## Sprint reports

- [Sprint 1 summary](docs/SPRINT_1_SUMMARY.md)

## Run the system (Frontend flow)

1. Install dependencies:
   - `pip install -r requirements.txt`
2. Start the server:
   - `python main.py`
3. Open the app in your browser (default port `8001`):
   - Home: `http://127.0.0.1:8001/`
   - Login: `http://127.0.0.1:8001/login`
   - Register: `http://127.0.0.1:8001/join`
   - Student dashboard: `http://127.0.0.1:8001/dashboard/student`
   - Admin dashboard: `http://127.0.0.1:8001/dashboard/admin`

Notes:
- Dashboards are visible only for authenticated sessions.
- After login, users are redirected to the dashboard that matches their role.

## Project structure (files and folders)

Top-level files:
- `main.py` — local entry point for running the Flask app (`python main.py`), default port `8001`.
- `app.py` — main Flask application: routes, session handling, dashboard APIs, and role guards.
- `setup_sincit_db.py` — database bootstrap script (creates/updates schema, indexes, and seed admin user).
- `wsgi.py` — WSGI entry point for production servers.
- `requirements.txt` — Python dependencies used by app and CI.

Folders:
- `app_core/` — core backend modules:
  - `db.py` — MongoDB connection manager and database constants.
  - `user_service.py` — user/domain logic: validation, auth, role normalization, user CRUD helpers.
  - `integrity_rules.py` / `system_entities.py` — validation and shared entity/audit helpers.
- `app_core/learning/` — learning modules + quiz defaults/services.
- `templates/` — server-rendered HTML pages (Flask/Jinja):
  - `home.html` — landing page.
  - `login.html` / `register.html` / `welcome.html` — auth flow pages.
  - `dashboard_student.html` — student dashboard UI.
  - `dashboard_admin.html` — admin dashboard and user-management UI.
  - `module_learning.html` — module entry page (learning flow start).
- `static/` — static assets:
  - `syncit.css` — shared stylesheet for all pages/dashboards.
- `tests/` — automated test suite:
  - `tests/unit/` — fast unit tests (API doubles, services, rules).
  - `tests/integration/` — Mongo-backed integration tests (`test_*_integration.py`).
  - `tests/qa/` — longer QA / integrity checks (entity integrity, module/quiz QA).
  - `fake_collection.py` — in-memory fake Mongo collection shared by unit tests.
- `docs/` — project documentation:
  - `ROLES_AND_PERMISSIONS.md` — role model and permission matrix.
- `.github/workflows/` — CI configuration:
  - `ci.yml` — GitHub Actions pipeline (`build` then `test`).

## System flow (high-level)

```mermaid
flowchart TD
    A[Open Home / Login page] --> B[POST /api/session/login]
    B --> C{Credentials valid?}
    C -- No --> D[Show login error]
    C -- Yes --> E[Create session cookie]
    E --> F{Role}
    F -- student --> G[GET /dashboard/student]
    F -- admin --> H[GET /dashboard/admin]
    G --> I[GET /api/student/home]
    I --> J[Render learning modules list]
    J --> K[Select module]
    K --> L[GET /learn/<module_id>]
```

Notes:
- Module list is shown only for authenticated student sessions.
- Admin sessions are redirected to the admin dashboard and do not use student module flow.

## Backend API

1. Install dependencies:
   - `pip install -r requirements.txt`
2. Run API server:
   - `python main.py`
3. Endpoints:
   - `POST /api/users` with JSON body: `userName`, `email`, `password`. Optional legacy `name` / `fullName` are not stored; self-registration always creates `student`.
   - `POST /api/session/login` with JSON body: `email`, `password` — returns `role`, `userName`, `email`, and `redirect` (`/dashboard/student` for students, `/dashboard/admin` for admins); sets a session cookie
   - `GET /api/dashboard` — **authenticated session only** (`401` if not signed in). JSON: `welcomeText`, `displayName`, `email`, `userName`, `role`, and `modules` (usually an empty list: the student dashboard and admin dashboard pages already provide navigation and tools, so duplicate links are omitted).
   - `GET /api/student/home` — **student session only** (`401` if not signed in, `403` for admin). JSON for the student dashboard: `welcomeText`, `displayName`, `profile` (`email`, `userName`, `role`), `stats` (lesson/module/hour/streak counters — placeholders until tied to course data), `progressPercent`, `history` (activity log; empty until recorded), and `learningModules` (navigation targets; placeholders marked `status: "soon"` until routes exist).
   - `GET /api/session/me` — current session (`authenticated`, `role`, …)
   - `POST /api/session/logout` — clears session
  - `GET /api/admin/users` — **admin** session; JSON `{ "users": [ { "id", "email", "userName", "role" }, ... ], "summary": { "total", "admins", "students" } }` (legacy `lecturer` and `user` are normalized).
   - `POST /api/admin/users` — same session; create user JSON: `email`, `role` (`admin` or `student`), `password` (8+ chars), and `name` and/or `userName` (username rules apply; name is used to derive a handle when needed). Duplicate email/username → `409`.
   - `GET /api/users?email=<value>` or `GET /api/users?user_id=<value>`
   - `PUT /api/users/<user_id>` — **admin** only; JSON body: `userName`, `email`, `password` (optional), `role` (`admin` or `student`). Duplicate email/username on another account → `409`.
   - `DELETE /api/users/<user_id>` — **admin** only; deleting your own account is rejected (`403`). Successful create/update/delete are logged (`AUDIT …`) server-side.
   - `GET /api/health/db` for database connection health

Web UI: `GET /login`, `GET /dashboard/student`, `GET /dashboard/admin` (dashboards require an active session; wrong role is redirected). Legacy `GET /dashboard/lecturer` still redirects to the same admin area. Set `FLASK_SECRET_KEY` or `SECRET_KEY` in production for session signing.

**Session lifetime:** The login cookie is a **browser session** cookie (not “remember me”): closing the **browser** typically ends the session, so the next visit requires signing in again. **Log out** always clears the session immediately. (Keeping one tab open or only closing a tab may still leave the browser process running, so the cookie can remain until the whole browser is closed.)

Database connection handling:
- Uses `MONGO_URI` environment variable (default: `mongodb://localhost:27017`)
- Retries MongoDB connection automatically before failing
- Returns graceful `503` API responses when DB is unavailable

## Tests

- Run all tests (recurses into `unit/`, `integration/`, `qa/`):
  - `python -m unittest discover -s tests -p "test_*.py"`

## Continuous integration (GitHub Actions)

The workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs automatically when you **push** commits to any branch and when you open or update a **pull request** against this repository. You can also run it manually from the GitHub **Actions** tab (**Run workflow**).

Each run installs dependencies from `requirements.txt`, performs a build/syntax check (`compileall`), runs a smoke startup/routes check, and executes the unit test suite on Python **3.12**.

After all CI jobs pass, the workflow creates and uploads a downloadable build artifact (`syncit-<commit-sha>.zip`) from the run page.

Fix any failing job before merging; the summary appears in the workflow run and in the job summary panel.
