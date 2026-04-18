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
- `role` (`admin`, `user`, `student`, or `lecturer`, required; self-registration uses `student` or `lecturer` via `accountType` on the form / API)

It also creates schema validation and a unique email index.

## Roles and permissions

See **[docs/ROLES_AND_PERMISSIONS.md](docs/ROLES_AND_PERMISSIONS.md)** for defined roles (student, lecturer, admin, user), what each role can do in the UI and API, and a short stakeholder review checklist.

## Backend API

1. Install dependencies:
   - `pip install -r requirements.txt`
2. Run API server:
   - `python main.py`
3. Endpoints:
   - `POST /api/users` with JSON body: `userName`, `email`, `password`, optional `accountType` (`student` \| `lecturer`; default `student`). Optional legacy `name` / `fullName` are not stored; `role` is only honored for `student`/`lecturer` (not `admin`).
   - `POST /api/session/login` with JSON body: `email`, `password` — returns `role`, `userName`, `email`, and `redirect` (`/dashboard/student` for students, `/dashboard/admin` for admins and lecturers); sets a session cookie
   - `GET /api/session/me` — current session (`authenticated`, `role`, …)
   - `POST /api/session/logout` — clears session
   - `GET /api/admin/users` — **admin or lecturer** session; JSON `{ "users": [ { "id", "email", "userName", "role" }, ... ] }`
   - `POST /api/admin/users` — same session; create user JSON: `email`, `role`, `password` (8+ chars), and `name` and/or `userName` (username rules apply; name is used to derive a handle when needed). Duplicate email/username → `409`.
   - `GET /api/users?email=<value>` or `GET /api/users?user_id=<value>`
   - `PUT /api/users/<user_id>` — **admin or lecturer** only; JSON body: `userName`, `email`, `password` (optional), `role`. Duplicate email/username on another account → `409`.
   - `DELETE /api/users/<user_id>` — **admin or lecturer** only; deleting your own account is rejected (`403`). Successful create/update/delete are logged (`AUDIT …`) server-side.
   - `GET /api/health/db` for database connection health

Web UI: `GET /login`, `GET /dashboard/student`, `GET /dashboard/admin` (dashboards require an active session; wrong role is redirected). **Lecturers** use the **admin** dashboard and `GET /api/admin/users`; `GET /dashboard/lecturer` redirects there. Set `FLASK_SECRET_KEY` or `SECRET_KEY` in production for session signing.

Database connection handling:
- Uses `MONGO_URI` environment variable (default: `mongodb://localhost:27017`)
- Retries MongoDB connection automatically before failing
- Returns graceful `503` API responses when DB is unavailable

## Tests

- Run all tests:
  - `python -m unittest discover -s tests -p "test_*.py"`
