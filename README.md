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
   - `GET /api/admin/users` — **admin or lecturer** session; JSON `{ "users": [ { "email", "userName", "role" }, ... ] }`
   - `GET /api/users?email=<value>` or `GET /api/users?user_id=<value>`
   - `PUT /api/users/<user_id>` with JSON body fields: `userName`, `password`, `role`
   - `DELETE /api/users/<user_id>`
   - `GET /api/health/db` for database connection health

Web UI: `GET /login`, `GET /dashboard/student`, `GET /dashboard/admin` (dashboards require an active session; wrong role is redirected). **Lecturers** use the **admin** dashboard and `GET /api/admin/users`; `GET /dashboard/lecturer` redirects there. Set `FLASK_SECRET_KEY` or `SECRET_KEY` in production for session signing.

Database connection handling:
- Uses `MONGO_URI` environment variable (default: `mongodb://localhost:27017`)
- Retries MongoDB connection automatically before failing
- Returns graceful `503` API responses when DB is unavailable

## Tests

- Run all tests:
  - `python -m unittest discover -s tests -p "test_*.py"`
