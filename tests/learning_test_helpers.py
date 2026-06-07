"""Shared helpers for learner phase gating in tests."""

from __future__ import annotations

from typing import Any

from app_core.learning.modules_defaults import BUILTIN_LEARNING_MODULES
from app_core.learning.progress_service import (
    mark_student_lesson_completed,
    mark_student_practice_completed,
)
from app_core.learning.questions_service import practice_section_ids_for_module


def open_module(client, module_id: str, *, follow_redirects: bool = True):
    """Hit module entry URL (redirects to lesson or practice in phased flow)."""
    return client.get(f"/learn/{module_id}", follow_redirects=follow_redirects)


def section_ids_for_module(module_id: str, modules_collection: Any = None) -> list[str]:
    mod = None
    if modules_collection is not None:
        try:
            mod = modules_collection.find_one({"moduleId": module_id})
        except Exception:
            mod = None
    if not mod:
        mod = next(
            (m for m in BUILTIN_LEARNING_MODULES if m.get("moduleId") == module_id),
            None,
        )
    if not mod:
        return []
    out: list[str] = []
    for sec in mod.get("sections") or []:
        sid = str(sec.get("sectionId") or sec.get("id") or "").strip()
        if sid:
            out.append(sid)
    return out


def complete_all_module_lessons(
    *,
    progress_collection: Any,
    modules_collection: Any,
    user_id: Any,
    module_id: str = "devops-intro",
) -> None:
    """Mark every lesson read (required before practice or quiz APIs)."""
    for sid in section_ids_for_module(module_id, modules_collection):
        mark_student_lesson_completed(
            progress_collection,
            modules_collection,
            user_id=user_id,
            module_id=module_id,
            section_id=sid,
        )


def unlock_module_quiz_phases(
    *,
    progress_collection: Any,
    modules_collection: Any,
    questions_collection: Any,
    user_id: Any,
    module_id: str = "devops-intro",
) -> None:
    """Mark all lessons and practice complete so quiz submission APIs are allowed."""
    complete_all_module_lessons(
        progress_collection=progress_collection,
        modules_collection=modules_collection,
        user_id=user_id,
        module_id=module_id,
    )
    for sid in practice_section_ids_for_module(questions_collection, module_id):
        mark_student_practice_completed(
            progress_collection,
            modules_collection,
            user_id=user_id,
            module_id=module_id,
            section_id=sid,
        )
