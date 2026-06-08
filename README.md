# BS-PMC-26-Team3 (SyncIt)

Flask learning platform with role-based dashboards, module lessons, quizzes, and admin tools for lecturers.

## Quick start

1. **Python 3.12** and a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **MongoDB Atlas** (see below) — create a `.env` file in the project root with your connection string.

3. **Bootstrap the database** (collections, indexes, seed data, default admin):

   ```bash
   python setup_sincit_db.py
   ```

4. **Run the app:**

   ```bash
   python main.py
   ```

5. Open in the browser (default port **8001**):

   | Page | URL |
   |------|-----|
   | Home | `http://127.0.0.1:8001/` |
   | Login | `http://127.0.0.1:8001/login` |
   | Register | `http://127.0.0.1:8001/join` |
   | Student dashboard (home) | `http://127.0.0.1:8001/dashboard/student` |
   | My learning (all modules) | `http://127.0.0.1:8001/learning-modules` |
   | Available courses | `http://127.0.0.1:8001/available-courses` |
   | Quiz results | `http://127.0.0.1:8001/quiz-results` |
   | Student settings | `http://127.0.0.1:8001/settings` |
   | CI/CD simulation | `http://127.0.0.1:8001/cicd-simulation` |
   | Admin dashboard (lecturers) | `http://127.0.0.1:8001/dashboard/admin` |
   | Admin users | `http://127.0.0.1:8001/admin/users` |
   | Admin student analytics | `http://127.0.0.1:8001/admin/student-analytics` |
   | Admin learning modules | `http://127.0.0.1:8001/admin/learning-modules` |

On startup, `main.py` prints whether Atlas is reachable. If you see a MongoDB warning, fix `.env` and [Atlas Network Access](#mongodb-atlas-not-local) before testing login or quizzes.

**Default admin login** (created by `setup_sincit_db.py` when no admin exists yet):

| | |
|---|---|
| Email | `safaa1@gmail.com` |
| Password | `safaa123` |

Sign in at `/login` — you should be redirected to `/dashboard/admin`.

---

## MongoDB Atlas (not local)

**Local development uses MongoDB Atlas only.** The app does **not** connect to `mongodb://localhost:27017` on your machine unless `CI=true` (GitHub Actions). Everyone on the team should use the same Atlas cluster (or a dedicated Atlas database per developer) via `MONGO_URI`.

### 1. Create or use a cluster on Atlas

1. Sign in at [MongoDB Atlas](https://www.mongodb.com/cloud/atlas).
2. Create a cluster (free tier is fine) or use the team cluster.
3. **Database Access** — create a database user with read/write on your database.
4. **Network Access** — add your current IP (or `0.0.0.0/0` only for short local testing; prefer IP allowlist for real use).
5. **Connect** → **Drivers** → copy the connection string (`mongodb+srv://...`).

### 2. Configure `.env`

Create a file named `.env` in the project root (never commit real passwords):

```env
# Required — Atlas connection string
MONGO_URI=mongodb+srv://<user>:<password>@<cluster-host>/?retryWrites=true&w=majority&appName=SyncIt

# Optional — database name on that cluster (default: syncit_db)
DATABASE_NAME=syncit_db

# Optional — first admin created by setup_sincit_db.py if none exists
DEFAULT_ADMIN_EMAIL=safaa1@gmail.com
DEFAULT_ADMIN_PASSWORD=safaa123

# Optional — Flask session signing (set in production)
FLASK_SECRET_KEY=change-me-in-production

# Optional — server port (default 8001)
PORT=8001
```

Replace `<user>`, `<password>`, and `<cluster-host>` with your Atlas values. URL-encode special characters in the password.

### 3. Bootstrap / update the database

Run whenever you set up a new machine, new Atlas database, or need schema + seed data refreshed:

```bash
python setup_sincit_db.py
```

This connects to Atlas using `MONGO_URI` and ensures:

| Area | Collections |
|------|-------------|
| **Platform** | `core_users`, `core_profiles`, `core_audit` |
| **Access** | `access_roles` (permissions stored on each role) |
| **Learning** | `lms_modules`, `lms_questions`, `lms_progress`, `lms_quizzes`, `lms_history`, `lms_cicd_simulation` |

Ten collections total. Quiz answers live inside each `lms_quizzes` document instead of a separate attempts table.

Re-run setup after pulling to migrate an existing Atlas database in place:

```bash
python setup_sincit_db.py
```

It also:

- Applies collection validators and indexes.
- Seeds built-in roles, permissions, and learning modules.
- Seeds quiz questions (per module) when collections are empty.
- Creates a default **admin** account if no admin exists yet (`DEFAULT_ADMIN_EMAIL` / `DEFAULT_ADMIN_PASSWORD`).

To **replace** seeded quiz questions with the latest built-in set:

```bash
REFRESH_LEARNING_QUESTIONS=1 python setup_sincit_db.py
```

User documents use `userName`, `email`, `passwordHash`, and `role` (`admin` or `student`). Legacy `user` → `student` and `lecturer` → `admin` at runtime.

### 4. Verify connection

```bash
# After starting the server:
curl http://127.0.0.1:8001/api/health/db
```

Expect `"mongodb": "reachable"` and a `collections` map listing the collections above.

### CI vs local

| Environment | MongoDB |
|-------------|---------|
| **Your laptop** | Atlas via `MONGO_URI` in `.env` (`mongodb+srv://...`) |
| **GitHub Actions** | Local MongoDB 7 service (`CI=true`, `MONGO_URI=mongodb://127.0.0.1:27017`) |

---

## Roles and permissions

See **[docs/ROLES_AND_PERMISSIONS.md](docs/ROLES_AND_PERMISSIONS.md)** for the full matrix.

| Role | Dashboard | Typical capabilities |
|------|-----------|----------------------|
| **student** | `/dashboard/student` | Modules, progress, quizzes, own profile |
| **admin** (lecturer) | `/dashboard/admin` | User management, **view each student’s progress and quiz results** |

Legacy `lecturer` accounts behave as **admin** in the UI and API.

---

## Features (current)

### Students

- **Dashboard** — overall progress, stats, learning modules, resume link, quiz results list.
- **My learning** — enrolled modules with progress filters and search (`/learning-modules`).
- **Available courses** — browse and request enrollment (`/available-courses`).
- **Phased modules** — lesson → practice → quiz per section (`/learn/<module_id>`).
- **Progress** — stored in `lms_progress` (sections seen/completed, lesson and quiz phases).
- **Quiz results** — submissions in `lms_quizzes`; list and detail at `/quiz-results`.
- **Settings** — profile edit, password change, theme preference (`/settings`).
- **CI/CD simulation** — interactive pipeline run (`/cicd-simulation`).
- **AI assistant** — in-app chat widget on student workspace pages.
- **Notifications** — enrollment and activity alerts in the header.
- **Dark / light mode** — toggle with persistence across sessions.

### Admins / lecturers

- **User management** — list, create, edit, delete users (`/admin/users`).
- **Student analytics** — per-student progress, quiz history, and charts (`/admin/student-analytics`).
- **Learning modules** — create/edit courses, sections, and practice/quiz questions (`/admin/learning-modules`).
- **CI/CD simulation content** — manage simulation steps (`/admin/cicd-simulation`).
- **Enrollment requests** — review student course requests from the modules admin page.

APIs (admin session required):

- `GET /api/admin/students/<user_id>/analytics`
- `GET /api/admin/students/<user_id>/quiz-results/<submission_id>`
- `GET|PUT /api/admin/modules/<module_id>/questions`

---

## Environment variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `MONGO_URI` | Yes (local dev) | — | Atlas `mongodb+srv://...` connection string |
| `DATABASE_NAME` | No | `syncit_db` | Database name on the cluster |
| `DEFAULT_ADMIN_EMAIL` | No | `safaa1@gmail.com` | Seed admin email |
| `DEFAULT_ADMIN_PASSWORD` | No | `safaa123` | Seed admin password |
| `FLASK_SECRET_KEY` / `SECRET_KEY` | Production | dev placeholder | Session cookie signing |
| `PORT` | No | `8001` | HTTP port for `main.py` |
| `SESSION_LIFETIME_HOURS` | No | `24` | Max session lifetime if permanent sessions are enabled |
| `REFRESH_LEARNING_QUESTIONS` | No | — | Set to `1` when running `setup_sincit_db.py` to refresh quiz seeds |
| `SMTP_HOST` | For Gmail sign-in | — | e.g. `smtp.gmail.com` |
| `SMTP_PORT` | No | `587` | SMTP port (STARTTLS) |
| `SMTP_USERNAME` | For Gmail sign-in | — | Your Gmail address |
| `SMTP_PASSWORD` | For Gmail sign-in | — | [Gmail App Password](https://myaccount.google.com/apppasswords) |
| `SMTP_FROM` | No | `SMTP_USERNAME` | From address on verification emails |
| `GMAIL_ONLY_ENFORCE` | No | `1` | Set to `0` to allow non-Gmail addresses (dev only) |
| `EMAIL_VERIFICATION_ENFORCE` | No | `0` | Set to `1` to require a 4-digit email code when registering |

**Gmail sign-in:** Registration and login require an `@gmail.com` address (or `@googlemail.com`). Email verification codes are **off by default**; set `EMAIL_VERIFICATION_ENFORCE=1` and configure SMTP to enable them for registration.

---

## Backend API (summary)

Base URL: `http://127.0.0.1:8001` (or your `PORT`).

**Auth**

- `POST /api/users` — register (always `student`; Gmail + 4-digit verification when enforced)
- `POST /api/session/login` — sign in with Gmail and password
- `POST /api/session/login` — returns `role`, `redirect`
- `GET /api/session/me` — current session
- `POST /api/session/logout`

**Student (learner session)**

- `GET /api/student/home` — dashboard payload (progress, modules, resume)
- `GET /api/student/learning-progress` — aggregate progress; `POST` to save section position / completion
- `GET /api/student/modules` — published modules
- `GET /api/student/modules/<module_id>` — module + section progress
- `GET /api/student/modules/<module_id>/questions` — quiz/practice questions
- `POST /api/student/modules/<module_id>/answers` — submit module quiz
- `GET /api/student/quiz-results` — list submissions
- `GET /api/student/quiz-results/<submission_id>` — one submission detail
- `GET /api/student/learning-history` — learner activity log
- `GET /api/student/notifications` — notification list
- `GET|PUT /api/profile/theme` — theme preference
- `GET /api/student/cicd-simulation/run` — run pipeline simulation
- `POST /api/student/ai-chat` — AI assistant message

**Admin**

- `GET|POST /api/admin/users` — list/create users (+ `summary` counts)
- `GET /api/admin/students/<user_id>/analytics` — student progress + quiz list
- `GET /api/admin/students/<user_id>/quiz-results/<submission_id>` — quiz detail for staff
- `PUT /api/users/<user_id>` / `DELETE /api/users/<user_id>` — admin only
- `GET|POST /api/admin/modules` — learning module CRUD
- `GET|PUT /api/admin/modules/<module_id>/questions` — practice/quiz authoring

**Health**

- `GET /api/health/db` — MongoDB reachability and collection names

**Session cookies:** browser-session style (sign in again after closing the browser in normal use). Logout clears the session immediately.

---

## System flow (high-level)

```mermaid
flowchart TD
    A[Login] --> B{Role}
    B -- student --> C[Student dashboard]
    C --> D[Learn module / quiz]
    D --> E[(Atlas: learning_progress + quiz_results)]
    B -- admin --> F[Admin dashboard]
    F --> G[Click student name]
    G --> H[GET /api/admin/students/id/analytics]
    H --> E
```

---

## Project structure

| Path | Purpose |
|------|---------|
| `main.py` | Run locally (`python main.py`) |
| `app.py` | Flask routes, sessions, APIs |
| `setup_sincit_db.py` | Atlas bootstrap (schema + seeds) |
| `app_core/db.py` | Atlas connection (`MONGO_URI`, `DATABASE_NAME`) |
| `app_core/user_service.py` | Users, auth, roles |
| `app_core/learning/` | Modules, questions, progress, admin analytics |
| `templates/` | HTML dashboards and learning UI |
| `static/syncit.css` | Shared styles |
| `tests/unit/` | Fast tests (in-memory fakes) |
| `tests/integration/` | Mongo-backed `*_integration.py` |
| `tests/qa/` | QA / integrity suites |
| `docs/` | Roles, file map, sprint summaries, SPMP, QA plan |
| `.github/workflows/ci.yml` | CI: build, smoke (Atlas-like flows on CI Mongo), unit tests, integration |

See **[docs/FILE_MAP.md](docs/FILE_MAP.md)** for a fuller file map.

---

## Tests

```bash
# All unit + QA tests (excludes *integration* by convention in CI; locally you can run all):
python -m unittest discover -s tests -p "test_*.py"

# Admin student analytics only:
python -m unittest tests.unit.test_admin_analytics_service tests.unit.test_admin_student_analytics -v
```

Integration tests need a reachable MongoDB (`MONGO_URI` + `DATABASE_NAME`); use Atlas or CI-style local Mongo with `CI=true`.

---

## Continuous integration (GitHub Actions)

Workflow: [`.github/workflows/ci.yml`](.github/workflows/ci.yml)

Runs on push/PR and manually. Jobs:

| Job | What it does |
|-----|----------------|
| **build** | Install deps, `compileall` |
| **smoke** | CI Mongo + `setup_sincit_db.py`, server startup, learner progress, **admin student analytics** smoke |
| **test** | All `tests/**/test_*.py` except `*_integration.py`; coverage gate on core modules |
| **integration** | `tests/**/test_*_integration.py` against CI Mongo |
| **package** | Upload `syncit-<sha>.zip` artifact |

Fix failing jobs before merging; download the artifact from the Actions run if needed.

---

## Continuous deployment (Azure)

Workflow: [`.github/workflows/cd.yml`](.github/workflows/cd.yml)

| Trigger | When CD runs |
|---------|----------------|
| **After CI on `main`** | Automatic — only if the [CI](.github/workflows/ci.yml) workflow completed successfully on `main` (typical path: merge `develop` → `main`). |
| **`workflow_dispatch`** | Manual emergency deploy from the Actions tab (must select the **`main`** branch). |

**GitHub Secrets (Settings → Secrets and variables → Actions):**

| Secret | Required | Purpose |
|--------|----------|---------|
| `AZURE_WEBAPP_PUBLISH_PROFILE` | Yes | App Service publish profile (same as today — never commit to the repo). |
| `AZURE_WEBAPP_URL` | No | Full site URL for post-deploy health check (e.g. `https://syncit.azurewebsites.net`). Defaults to `https://syncit.azurewebsites.net` if omitted. |

After deploy, CD calls **`GET /api/health/db`** and marks **Deploy Success** only when HTTP **200** and `"mongodb": "reachable"`.

Pushes to **`develop`** run CI only — they do **not** trigger CD.

### Emergency manual deploy

If automatic CD failed or you must redeploy without a new merge:

1. Open **GitHub → Actions → CD - Deploy to Azure**.
2. Click **Run workflow**, choose branch **`main`**, then **Run workflow**.
3. Wait for the run to finish; confirm **Deploy Success** in the health-check step.
4. Verify in the browser: `https://<your-app>.azurewebsites.net/api/health/db`

Alternative (local, requires Azure CLI login and publish profile XML):

```bash
# Install once: pip install azure-cli
az webapp deployment source config-zip \
  --resource-group <your-resource-group> \
  --name syncit \
  --src syncit-deploy.zip
```

Create `syncit-deploy.zip` from the repo root (same files as CI package: `app.py`, `app_core/`, `templates/`, `static/`, `requirements.txt`, `wsgi.py`, etc.).

---

## Documentation

| Document | Description |
|----------|-------------|
| [FILE_MAP.md](docs/FILE_MAP.md) | Codebase organised by feature |
| [ROLES_AND_PERMISSIONS.md](docs/ROLES_AND_PERMISSIONS.md) | RBAC matrix |
| [SPRINT_1_SUMMARY.md](docs/SPRINT_1_SUMMARY.md) | Sprint 1 — foundation (auth, roles, dashboard) |
| [SPRINT_2_SUMMARY.md](docs/SPRINT_2_SUMMARY.md) | Sprint 2 — learning, quizzes, admin users, CI |
| [SPRINT_3_SUMMARY.md](docs/SPRINT_3_SUMMARY.md) | Sprint 3 — full UX, analytics, deployment |
| [QA_PLAN_SPRINT_3.md](docs/QA_PLAN_SPRINT_3.md) | Quality assurance plan for Sprint 3 |
| [SPMP_6.1_CLASSIFICATION_STRATEGY.md](docs/SPMP_6.1_CLASSIFICATION_STRATEGY.md) | Risk classification categories |
| [SPMP_6.2_DESCRIPTION_PROBABILITY_SEVERITY.md](docs/SPMP_6.2_DESCRIPTION_PROBABILITY_SEVERITY.md) | Risk description, probability & severity |
