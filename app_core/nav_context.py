"""Build shared SyncIt navigation state for templates.

BSPMT3-296: student and admin workspaces use dedicated HTML pages (not hash links
on a single dashboard). ``STUDENT_NAV`` / ``ADMIN_NAV`` map nav labels to routes.
"""

from __future__ import annotations

from typing import Any, Callable

STUDENT_NAV = (
    ("student_dashboard", "Dashboard", "dashboard_student", "home"),
    ("student_modules", "My Learning", "student_learning_modules_page", "book"),
    ("student_courses", "Available courses", "student_available_courses_page", "search"),
    ("student_quizzes", "Quiz results", "student_quiz_results_list_page", "quiz"),
    ("student_settings", "Settings", "student_settings_page", "settings"),
)

ADMIN_NAV = (
    ("admin_dashboard", "Admin Portal", "dashboard_admin", "grid"),
    ("admin_users", "Registered Users", "admin_users_page", "users"),
    ("admin_analytics", "Student analytics", "admin_student_analytics_page", "chart"),
    ("admin_modules", "Modules", "admin_learning_modules_page", "book"),
    ("admin_cicd_simulation", "CI/CD Simulation", "admin_cicd_simulation_content_page", "pipeline"),
)


def resolve_active_nav(
    endpoint: str | None,
    *,
    role_key: str = "student",
    profile_query: bool = False,
) -> str:
    if profile_query:
        return "student_settings"
    endpoint = endpoint or ""
    if endpoint in {"student_profile_page", "student_settings_page"}:
        return "student_settings"
    if endpoint in {"dashboard_admin", "dashboard_lecturer"}:
        return "admin_dashboard"
    if endpoint == "admin_users_page":
        return "admin_users"
    if endpoint == "admin_student_analytics_page":
        return "admin_analytics"
    if endpoint == "admin_learning_modules_page":
        return "admin_modules"
    if endpoint in {"admin_cicd_simulation_page", "admin_cicd_simulation_content_page"}:
        return "admin_cicd_simulation"
    if endpoint == "student_learning_modules_page":
        return "student_modules"
    if endpoint == "student_available_courses_page":
        return "student_courses"
    if endpoint in {"student_quiz_results_list_page", "student_quiz_result_page"}:
        return "student_quizzes"
    if endpoint in {"student_module_page", "student_module_lesson_page", "student_module_practice_page", "student_module_quiz_page"}:
        return "student_modules"
    if role_key in {"admin", "lecturer"}:
        return "admin_dashboard"
    return "student_dashboard"


def build_syncit_nav(
    *,
    role_key: str,
    active_nav: str,
    url_for: Callable[..., str],
    has_users_read: bool = False,
) -> dict[str, Any]:
    is_admin = role_key in {"admin", "lecturer"} or has_users_read
    nav_rows = ADMIN_NAV if is_admin else STUDENT_NAV
    items = []
    for key, label, endpoint, icon in nav_rows:
        items.append(
            {
                "key": key,
                "label": label,
                "href": url_for(endpoint),
                "icon": icon,
                "active": key == active_nav,
            }
        )
    return {
        "items": items,
        "role": "admin" if is_admin else "student",
        "body_class": "syncit-has-app-nav",
        "logout_button_id": "dash-logout" if is_admin else "btn-logout",
    }
