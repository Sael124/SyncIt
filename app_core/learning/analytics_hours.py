"""Estimate learning hours per module for admin student analytics."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# Fallback when no history events exist for a module.
MINUTES_PER_SECTION_SEEN = 12
MINUTES_PER_SECTION_COMPLETED = 5
MINUTES_PER_QUIZ = 15
MINUTES_MODULE_OPENED = 5

# History-based session gaps (section.viewed events).
MINUTES_DEFAULT_VIEW = 12
MINUTES_QUIZ_EVENT = 15
MINUTES_MODULE_OPEN_EVENT = 5
MAX_SESSION_GAP_MINUTES = 45
SESSION_GAP_THRESHOLD_MINUTES = 120

_HISTORY_EVENT_TYPES = frozenset(
    {"section.viewed", "quiz.submitted", "module.opened", "progress.saved"}
)
_HISTORY_LIMIT = 500


def _as_utc(dt: Any) -> Optional[datetime]:
    if not isinstance(dt, datetime):
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _minutes_from_history_events(events: List[Dict[str, Any]]) -> float:
    """Sum estimated active minutes for one module from chronological history events."""
    dated: List[Tuple[datetime, str]] = []
    for row in events:
        at = _as_utc(row.get("occurredAt"))
        et = str(row.get("eventType") or "").strip()
        if at is not None and et in _HISTORY_EVENT_TYPES:
            dated.append((at, et))
    if not dated:
        return 0.0
    dated.sort(key=lambda item: item[0])
    total = 0.0
    prev_at: Optional[datetime] = None
    for at, et in dated:
        if et == "quiz.submitted":
            total += MINUTES_QUIZ_EVENT
        elif et == "module.opened":
            total += MINUTES_MODULE_OPEN_EVENT
        elif et == "progress.saved":
            total += 4
        elif et == "section.viewed":
            if prev_at is not None:
                gap = (at - prev_at).total_seconds() / 60.0
                if 0 < gap <= SESSION_GAP_THRESHOLD_MINUTES:
                    total += min(max(gap, 5.0), MAX_SESSION_GAP_MINUTES)
                else:
                    total += MINUTES_DEFAULT_VIEW
            else:
                total += MINUTES_DEFAULT_VIEW
        prev_at = at
    return total


def _minutes_from_progress_row(
    row: Dict[str, Any],
    *,
    quiz_count: int = 0,
) -> float:
    seen = int(row.get("sectionsSeenCount") or 0)
    completed = int(row.get("sectionsCompletedCount") or 0)
    minutes = (
        seen * MINUTES_PER_SECTION_SEEN
        + completed * MINUTES_PER_SECTION_COMPLETED
        + quiz_count * MINUTES_PER_QUIZ
    )
    if minutes <= 0 and int(row.get("completionPercent") or 0) > 0:
        minutes = max(MINUTES_DEFAULT_VIEW, int(row.get("completionPercent") or 0) // 5)
    return float(minutes)


def _load_history_by_module(
    history_collection: Any,
    *,
    user_id: Any,
) -> Dict[str, List[Dict[str, Any]]]:
    if history_collection is None or user_id is None:
        return {}
    try:
        cursor = history_collection.find(
            {"userId": user_id},
            sort=[("occurredAt", 1)],
            limit=_HISTORY_LIMIT,
        )
        rows = list(cursor) if cursor is not None else []
    except Exception:
        return {}
    by_module: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("moduleId") or "").strip()
        if mid:
            by_module[mid].append(row)
    return by_module


def _quiz_counts_by_module(quiz_results: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = defaultdict(int)
    for row in quiz_results or []:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("moduleId") or "").strip()
        if mid:
            counts[mid] += 1
    return counts


def attach_hours_to_progress(
    progress_payload: Dict[str, Any],
    quiz_results: List[Dict[str, Any]],
    *,
    history_collection: Any = None,
    user_id: Any = None,
    module_titles: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Add ``hoursSpent`` on each ``byModule`` row, plus ``hoursTotal`` and ``hoursByModule``.

    Uses learning history when available; otherwise estimates from sections seen/completed
    and quiz submissions.
    """
    by_module = progress_payload.get("byModule") or []
    if not isinstance(by_module, list):
        by_module = []

    history_by_module = _load_history_by_module(history_collection, user_id=user_id)
    quiz_counts = _quiz_counts_by_module(quiz_results)
    titles = module_titles or {}

    hours_map: Dict[str, float] = {}
    for row in by_module:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("moduleId") or "").strip()
        if not mid:
            continue
        hist = history_by_module.get(mid) or []
        if hist:
            minutes = _minutes_from_history_events(hist)
        else:
            minutes = _minutes_from_progress_row(row, quiz_count=quiz_counts.get(mid, 0))
        if minutes <= 0 and quiz_counts.get(mid, 0):
            minutes = quiz_counts[mid] * MINUTES_PER_QUIZ
        hours_map[mid] = round(minutes / 60.0, 1)

    total_hours = round(sum(hours_map.values()), 1)
    hours_list: List[Dict[str, Any]] = []
    for row in by_module:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("moduleId") or "").strip()
        if not mid:
            continue
        hours = hours_map.get(mid, 0.0)
        row["hoursSpent"] = hours
        row["minutesSpent"] = int(round(hours * 60))
        title = str(row.get("title") or titles.get(mid) or mid).strip()
        hours_list.append(
            {
                "moduleId": mid,
                "title": title,
                "hoursSpent": hours,
                "minutesSpent": row["minutesSpent"],
                "completionPercent": int(row.get("completionPercent") or 0),
            }
        )
    hours_list.sort(key=lambda item: (-float(item.get("hoursSpent") or 0), item.get("title") or ""))

    progress_payload["hoursTotal"] = total_hours
    progress_payload["hoursByModule"] = hours_list
    return progress_payload
