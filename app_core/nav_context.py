"""Role-based navigation for authenticated SyncIt HTML pages."""

from __future__ import annotations

from typing import Any, Callable

# Flask request.endpoint values grouped to a nav item id.
STUDENT_ENDPOINT_NAV: dict[str, str] = {
    "dashboard_student": "home",
    "student_module_page": "modules",
    "student_quiz_results_list_page": "grades",
    "student_quiz_result_page": "grades",
}

ADMIN_ENDPOINT_NAV: dict[str, str] = {
    "dashboard_admin": "home",
    "dashboard_lecturer": "home",
}

NAV_ICONS: dict[str, str] = {
    "home": "nav-icon-home",
    "modules": "nav-icon-book",
    "grades": "nav-icon-chart",
    "profile": "nav-icon-user",
    "learning_modules": "nav-icon-book",
    "student_analytics": "nav-icon-chart",
    "registered_users": "nav-icon-users",
}


def resolve_active_nav(
    endpoint: str | None,
    *,
    role_key: str,
    profile_query: bool = False,
) -> str:
    ep = (endpoint or "").strip()
    if profile_query and role_key == "student":
        return "profile"
    if role_key in ("admin", "lecturer"):
        return ADMIN_ENDPOINT_NAV.get(ep, "home")
    return STUDENT_ENDPOINT_NAV.get(ep, "home")


def build_syncit_nav(
    *,
    role_key: str,
    active_nav: str,
    url_for: Callable[..., str],
    has_users_read: bool,
) -> dict[str, Any] | None:
    """Build template context for ``partials/app_nav.html``."""
    role = (role_key or "student").strip().lower()
    is_staff = role in ("admin", "lecturer")

    if is_staff:
        items = [
            {
                "id": "home",
                "label": "Dashboard",
                "href": url_for("dashboard_admin"),
                "icon": NAV_ICONS["home"],
                "active": active_nav == "home",
            },
            {
                "id": "learning_modules",
                "label": "Learning Modules",
                "href": f"{url_for('dashboard_admin')}#learning-modules",
                "icon": NAV_ICONS["learning_modules"],
                "active": active_nav == "learning_modules",
            },
            {
                "id": "student_analytics",
                "label": "Student Analytics",
                "href": f"{url_for('dashboard_admin')}#student-analytics",
                "icon": NAV_ICONS["student_analytics"],
                "active": active_nav == "student_analytics",
            },
        ]
        if has_users_read:
            items.append(
                {
                    "id": "registered_users",
                    "label": "Registered Users",
                    "href": f"{url_for('dashboard_admin')}#registered-users",
                    "icon": NAV_ICONS["registered_users"],
                    "active": active_nav == "registered_users",
                }
            )
        return {
            "portal_title": "Admin Portal",
            "nav_items": items,
            "logout_button_id": "dash-logout",
            "show_theme_toggle": True,
            "body_class": "syncit-has-app-nav syncit-admin-nav",
        }

    items = [
        {
            "id": "home",
            "label": "Dashboard",
            "href": url_for("dashboard_student"),
            "icon": NAV_ICONS["home"],
            "active": active_nav == "home",
        },
        {
            "id": "modules",
            "label": "Modules",
            "href": f"{url_for('dashboard_student')}#student-modules",
            "icon": NAV_ICONS["modules"],
            "active": active_nav == "modules",
        },
        {
            "id": "grades",
            "label": "Quiz results",
            "href": url_for("student_quiz_results_list_page"),
            "icon": NAV_ICONS["grades"],
            "active": active_nav == "grades",
        },
        {
            "id": "profile",
            "label": "Profile",
            "href": f"{url_for('dashboard_student')}?profile=1",
            "icon": NAV_ICONS["profile"],
            "active": active_nav == "profile",
            "open_profile": True,
        },
    ]
    return {
        "portal_title": "My Learning",
        "nav_items": items,
        "logout_button_id": "btn-logout",
        "show_theme_toggle": True,
        "body_class": "syncit-has-app-nav syncit-student-nav",
    }
