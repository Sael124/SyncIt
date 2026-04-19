# BS-PMC-26-Team3

## MongoDB setup (`SincIt`)

1. Install dependency:
   - `pip install pymongo`
2. Optional: set custom Mongo URI:
   - PowerShell: `$env:MONGO_URI="mongodb://localhost:27017"`
3. Run:
   - `python setup_sincit_db.py`

The script creates this collection in `SincIt`:
- `users`

`users` fields:
- `userName` (string, required, unique sparse index)
- `email` (string, required, unique)
- `passwordHash` (string, required)
- `role` (`admin` or `student`, required; legacy `user` is treated as `student`, and legacy `lecturer` is treated as `admin`)

It also creates schema validation and a unique email index.

## Roles and permissions

See **[docs/ROLES_AND_PERMISSIONS.md](docs/ROLES_AND_PERMISSIONS.md)** for the defined roles (`student`, `admin`) and what each role can do in the UI and API.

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

- Run all tests:
  - `python -m unittest discover -s tests -p "test_*.py"`

## Continuous integration (GitHub Actions)

The workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs automatically when you **push** commits to any branch and when you open or update a **pull request** against this repository. You can also run it manually from the GitHub **Actions** tab (**Run workflow**).

Each run installs dependencies from `requirements.txt`, checks Python syntax (`compileall`), and executes the unit test suite on Python **3.10** through **3.14**. Fix any failing job before merging; the summary appears in the workflow run and in the job summary panel.
