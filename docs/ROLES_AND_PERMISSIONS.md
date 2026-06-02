# User roles and permissions (SyncIt)

This document matches the **current application behavior** (Flask API + dashboards). Use it for onboarding, QA, and stakeholder review. When product rules change, update this file and the code together.

---

## Roles defined in the system

| Role | Typical use | How users get this role |
|------|----------------|-------------------------|
| **student** | Regular learners/users | Default self-registration |
| **admin** | Lecturer/staff + system administrators | Created in DB or assigned by admin user management |

Legacy note: if a stored role is `user`, the app normalizes it to `student`; if a stored role is `lecturer`, the app normalizes it to `admin` in API/session outputs.

---

## Permission model (summary)

| Capability | Student | Admin |
|------------|----------------|-------|
| Self-register (`POST /api/users`) | Yes | N/A (role not assignable via signup) |
| Log in / out, session (`/api/session/*`) | Yes | Yes |
| Student dashboard (`GET /dashboard/student`) | Yes | Redirects to admin dashboard |
| Admin dashboard + user management UI (`GET /dashboard/admin`) | No (redirect to student dashboard) | Yes |
| List users (`GET /api/admin/users`) | No (`403`) | Yes |
| Create users as admin (`POST /api/admin/users`) | No | Yes |
| Update any user (`PUT /api/users/<id>`) | No (`403`) | Yes |
| Delete a user (`DELETE /api/users/<id>`) | No (`403`) | Yes (not own account) |
| Lookup user by email or id (`GET /api/users?…`) | **Unauthenticated today** | Same |

`GET /api/admin/users` also returns `summary`: `{ "total", "admins", "students" }` (legacy roles are normalized before counting; see `user_service.list_registered_users`).

**Self-delete:** Admins cannot delete the account they are logged in as (`403`).

**Audit:** Successful admin create / update / delete actions are written to server logs with an `AUDIT` prefix (actor and target metadata).

---

## Actions by role (end-user oriented)

### Student

- Create an account on the public registration flow (always **student**; cannot self-assign **admin**).
- Log in; land on the **student** dashboard.
- Use session APIs (`/api/session/me`, logout).
- **Cannot** open the admin dashboard or call admin-only user APIs (`/api/admin/users`, mutating `PUT`/`DELETE` on `/api/users/<id>`).

### Admin (lecturer role in practice)

- Access the **admin** dashboard, list/create/edit/delete users (except deleting own account), assign roles **admin**/**student**.
- Legacy lecturer accounts are treated exactly as admin in runtime responses.

---

## Stakeholder review checklist

- [ ] Confirm whether legacy `lecturer` and `user` rows should be fully migrated in DB to canonical values (`admin`/`student`).
- [ ] Decide if **`GET /api/users`** should require authentication or be restricted (today it does not).
- [ ] Review whether user payloads from **`GET /api/users`** should omit **`passwordHash`** in production responses.

---

## Code references

- Role sets: `ALLOWED_ROLES`, `PRIVILEGED_ROLES` in `app_core/user_service.py`
- Route guards: `app.py` (`_privileged_session_error`, dashboard routes, `/api/admin/users`, `PUT`/`DELETE` `/api/users/<user_id>`)
