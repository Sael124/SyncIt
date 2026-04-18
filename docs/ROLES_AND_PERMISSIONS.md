# User roles and permissions (SyncIt)

This document matches the **current application behavior** (Flask API + dashboards). Use it for onboarding, QA, and stakeholder review. When product rules change, update this file and the code together.

---

## Roles defined in the system

| Role | Typical use | How users get this role |
|------|----------------|-------------------------|
| **student** | Learners | Default self-registration; optional `accountType: student` |
| **lecturer** | Course staff (teaching team) | Self-registration with `accountType: lecturer`, or created/updated by staff |
| **admin** | System / course administrators | Created in DB (e.g. `setup_sincit_db.py` initial admin) or assigned by staff via user management |
| **user** | Legacy / generic low-privilege | Stored in DB and allowed by schema; **not** offered on the public signup form. Treated like **student** for dashboards and privileged APIs |

**Privileged staff** (same permissions in the app today): **admin** and **lecturer** — see `PRIVILEGED_ROLES` in `user_service.py`.

---

## Permission model (summary)

| Capability | Student / User | Admin | Lecturer |
|------------|----------------|-------|----------|
| Self-register (`POST /api/users`) | Yes | N/A (role not assignable via signup) | N/A |
| Log in / out, session (`/api/session/*`) | Yes | Yes | Yes |
| Student dashboard (`GET /dashboard/student`) | Yes | Redirects to admin dashboard | Redirects to admin dashboard |
| Admin dashboard + user management UI (`GET /dashboard/admin`) | No (redirect to student dashboard) | Yes | Yes |
| List users (`GET /api/admin/users`) | No (`403`) | Yes | Yes |
| Create users as staff (`POST /api/admin/users`) | No | Yes | Yes |
| Update any user (`PUT /api/users/<id>`) | No (`403`) | Yes | Yes |
| Delete a user (`DELETE /api/users/<id>`) | No (`403`) | Yes (not own account) | Yes (not own account) |
| Lookup user by email or id (`GET /api/users?…`) | **Unauthenticated today** | Same | Same |

**Self-delete:** Staff cannot delete the account they are logged in as (`403`).

**Audit:** Successful staff create / update / delete actions are written to server logs with an `AUDIT` prefix (actor and target metadata).

---

## Actions by role (end-user oriented)

### Student (and **user**, in the UI)

- Create an account on the public registration flow (role **student** or **lecturer** only; cannot self-assign **admin**).
- Log in; land on the **student** dashboard.
- Use session APIs (`/api/session/me`, logout).
- **Cannot** open the admin dashboard or call staff-only user APIs (`/api/admin/users`, mutating `PUT`/`DELETE` on `/api/users/<id>`).

### Lecturer (staff — same tools as admin in this codebase)

- Same as **admin** below: **admin dashboard**, list/create/edit/delete users (except deleting own account), assign roles including **admin**, **lecturer**, **student**, **user**.
- After login, redirects target the **admin** dashboard (not a separate lecturer-only app area).

### Admin

- Everything under **Lecturer**, plus operational expectations (e.g. initial admin seed from `setup_sincit_db.py` in deployments that use it).

---

## Stakeholder review checklist

- [ ] Confirm whether **lecturer** and **admin** should remain **identical** in permissions (current product choice).
- [ ] Confirm whether **`user`** is still needed in the schema or should be phased out.
- [ ] Decide if **`GET /api/users`** should require authentication or be restricted (today it does not).
- [ ] Review whether user payloads from **`GET /api/users`** should omit **`passwordHash`** in production responses.

---

## Code references

- Role sets: `ALLOWED_ROLES`, `SELF_REGISTRATION_ROLES`, `PRIVILEGED_ROLES` in `user_service.py`
- Route guards: `app.py` (`_privileged_session_error`, dashboard routes, `/api/admin/users`, `PUT`/`DELETE` `/api/users/<user_id>`)
