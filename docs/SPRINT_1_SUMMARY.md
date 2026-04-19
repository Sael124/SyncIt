# Sprint 1 Summary

## Sprint details

- **Sprint:** 1
- **Dates:** 2026-04-05 to 2026-04-19
- **Sprint goal:** Build the core system foundation including user registration, login, role management, database integration, and the main dashboard.
- **Total user stories:** 13

## Epic status overview

| Epic | Status | Notes |
|------|--------|-------|
| User Role Management | Done | Roles and permissions model implemented in core flows. |
| Database Foundation | Partial | Initial DB structure implemented; remaining stories continue in next sprint. |
| User Login | Partial | Core login and role-based redirect implemented; related remaining stories continue in next sprint. |
| User Registration | Done | Registration, validation, and persistence implemented. |
| Main Dashboard | Done | Dashboard and learning-module visibility/selection flow implemented. |

## Delivered in Sprint 1

### 1) User Role Management (Done)

- Defined and enforced role-based access control in backend flows.
- Implemented role-aware dashboard/API access behavior for `student` and `admin`.
- Normalized legacy role values to current canonical behavior.

### 2) User Registration (Done)

- Implemented registration flow for new users.
- Added input validation and safe persistence to MongoDB.
- Integrated registration with login/session flow.

### 3) Main Dashboard (Done)

- Implemented role-based dashboard entry after login.
- Implemented student dashboard module list loading (`GET /api/student/home`).
- Added selectable module navigation flow to module entry page.

## Partially completed / carried to next sprint

### 1) Database Foundation (Partial)

- Initial schema, core entities, and storage integration are in place.
- Remaining user stories for this epic are scheduled for the next sprint.

### 2) User Login (Partial)

- Core credential verification and redirect behavior are implemented.
- Remaining user stories for this epic are scheduled for the next sprint.

## Risks and dependencies observed

- Finalizing role/permission definitions and related stories affects both login and database epics.
- Database integration remains a dependency for completing all authentication and user-management scenarios.
- Scope balancing was required to prioritize core foundation delivery inside Sprint 1 timeline.

## Next sprint focus (high level)

- Complete remaining user stories under **Database Foundation** and **User Login**.
- Continue hardening end-to-end permission, session, and integration behavior.
- Extend module and dashboard capabilities beyond the initial foundation delivered in Sprint 1.
