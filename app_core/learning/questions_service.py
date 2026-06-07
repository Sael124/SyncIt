import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from bson.errors import InvalidId

from app_core.learning.modules_service import get_published_module
from app_core.learning.progress_service import (
    mark_student_section_completed,
    upsert_student_section_progress,
)
from app_core.learning.questions_defaults import seed_builtin_questions_if_empty

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _isoformat_submitted(value: Any) -> Optional[str]:
    """UTC-ish ISO string for JSON APIs."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    return str(value)


def list_quiz_results_for_user(
    quiz_results_collection: Any,
    *,
    user_email: str,
    module_id: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """Return stored quiz submission summaries for one learner, newest first."""
    email = (user_email or "").strip().lower()
    if not email:
        return {"ok": False, "error": "user_email is required.", "status": 400}

    query: Dict[str, Any] = {"userEmail": email}
    mid = (module_id or "").strip()
    if mid:
        query["moduleId"] = mid

    try:
        lim = max(1, min(int(limit), 200))
    except (TypeError, ValueError):
        lim = 50

    try:
        cur = quiz_results_collection.find(query).sort([("submittedAt", -1)]).limit(lim)
        raw = list(cur)
    except Exception as exc:
        logger.exception("list_quiz_results_for_user failed")
        return {"ok": False, "error": "could not load quiz results.", "status": 500, "detail": str(exc)}

    items: List[Dict[str, Any]] = []
    for doc in raw:
        oid = doc.get("_id")
        items.append(
            {
                "submissionId": str(oid) if oid is not None else "",
                "moduleId": str(doc.get("moduleId", "")),
                "submittedAt": _isoformat_submitted(doc.get("submittedAt")),
                "graded": int(doc.get("graded") or 0),
                "correct": int(doc.get("correct") or 0),
                "incorrect": int(doc.get("incorrect") or 0),
                "scorePercent": int(doc.get("scorePercent") or 0),
                "totalInModule": int(doc.get("totalInModule") or 0),
                "answerCount": int(doc.get("answerCount") or 0),
            }
        )

    return {"ok": True, "data": {"results": items}, "status": 200}


def get_quiz_result_detail(
    quiz_results_collection: Any,
    attempts_collection: Any = None,
    *,
    user_email: str,
    submission_id: str,
) -> Dict[str, Any]:
    """Return one quiz submission summary plus per-question rows for the owning learner only."""
    email = (user_email or "").strip().lower()
    sid = (submission_id or "").strip()
    if not email:
        return {"ok": False, "error": "user_email is required.", "status": 400}
    if not sid:
        return {"ok": False, "error": "submission_id is required.", "status": 400}

    try:
        oid = ObjectId(sid)
    except InvalidId:
        return {"ok": False, "error": "submission_id is invalid.", "status": 400}

    try:
        doc = quiz_results_collection.find_one({"_id": oid, "userEmail": email})
    except Exception as exc:
        logger.exception("get_quiz_result_detail find_one failed")
        return {"ok": False, "error": "could not load quiz result.", "status": 500, "detail": str(exc)}

    if not doc:
        return {"ok": False, "error": "quiz result not found.", "status": 404}

    summary = {
        "submissionId": str(doc.get("_id", "")),
        "moduleId": str(doc.get("moduleId", "")),
        "submittedAt": _isoformat_submitted(doc.get("submittedAt")),
        "graded": int(doc.get("graded") or 0),
        "correct": int(doc.get("correct") or 0),
        "incorrect": int(doc.get("incorrect") or 0),
        "scorePercent": int(doc.get("scorePercent") or 0),
        "totalInModule": int(doc.get("totalInModule") or 0),
        "answerCount": int(doc.get("answerCount") or 0),
    }

    attempts_out: List[Dict[str, Any]] = []
    embedded = doc.get("answers")
    if isinstance(embedded, list) and embedded:
        for a in embedded:
            qoid = a.get("questionId")
            attempts_out.append(
                {
                    "questionId": str(qoid) if qoid is not None else "",
                    "selectedOptionId": str(a.get("selectedOptionId", "")),
                    "correct": bool(a.get("correct")),
                    "submittedAt": _isoformat_submitted(a.get("submittedAt")),
                }
            )
    elif attempts_collection is not None:
        try:
            ac = attempts_collection.find({"quizSubmissionId": oid, "userEmail": email}).sort(
                [("questionId", 1)]
            )
            for a in ac:
                qoid = a.get("questionId")
                attempts_out.append(
                    {
                        "questionId": str(qoid) if qoid is not None else "",
                        "selectedOptionId": str(a.get("selectedOptionId", "")),
                        "correct": bool(a.get("correct")),
                        "submittedAt": _isoformat_submitted(a.get("submittedAt")),
                    }
                )
        except Exception as exc:
            logger.exception("get_quiz_result_detail attempts find failed")
            return {"ok": False, "error": "could not load attempt details.", "status": 500, "detail": str(exc)}

    return {"ok": True, "data": {"summary": summary, "attempts": attempts_out}, "status": 200}


def sanitize_question(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Shape for clients: no correct answer or staff-only fields."""
    oid = doc.get("_id")
    qid = str(oid) if oid is not None else ""
    options = doc.get("options") or []
    safe_options: List[Dict[str, str]] = []
    for opt in options:
        if not isinstance(opt, dict):
            continue
        oid_opt = (opt.get("id") or "").strip()
        label = (opt.get("label") or "").strip()
        if oid_opt and label:
            safe_options.append({"id": oid_opt, "label": label})
    out = {
        "id": qid,
        "moduleId": (doc.get("moduleId") or "").strip(),
        "order": int(doc.get("order") or 0),
        "prompt": (doc.get("prompt") or "").strip(),
        "type": (doc.get("type") or "single_choice").strip(),
        "options": safe_options,
    }
    sid = (doc.get("sectionId") or "").strip()
    if sid:
        out["sectionId"] = sid
    role = (doc.get("questionRole") or "").strip()
    if role:
        out["questionRole"] = role
    return out


def list_questions_for_module(
    questions_collection: Any,
    module_id: str,
    *,
    section_id: Optional[str] = None,
    question_role: Optional[str] = None,
) -> Dict[str, Any]:
    mid = (module_id or "").strip()
    if not mid:
        return {"ok": False, "error": "module_id is required.", "status": 400}
    sid = (section_id or "").strip()
    role = (question_role or "").strip().lower()
    if role and role not in ("practice", "quiz"):
        return {"ok": False, "error": "questionRole must be practice or quiz.", "status": 400}
    try:
        seed_builtin_questions_if_empty(questions_collection, mid)
        query: Dict[str, Any] = {"moduleId": mid}
        if sid:
            query["sectionId"] = sid
        if role:
            query["questionRole"] = role
        cursor = questions_collection.find(query).sort([("order", 1), ("_id", 1)])
        raw = list(cursor)
    except Exception as exc:
        logger.exception("list_questions_for_module failed")
        return {"ok": False, "error": "could not load questions.", "status": 500, "detail": str(exc)}

    questions = [sanitize_question(d) for d in raw if d.get("prompt")]
    return {"ok": True, "data": {"moduleId": mid, "questions": questions}, "status": 200}


def practice_section_ids_for_module(questions_collection: Any, module_id: str) -> List[str]:
    """Section ids that have at least one practice question (for phase gating)."""
    mid = (module_id or "").strip()
    if not mid:
        return []
    seed_builtin_questions_if_empty(questions_collection, mid)
    ids: set[str] = set()
    try:
        for doc in questions_collection.find({"moduleId": mid, "questionRole": "practice"}):
            sid = str(doc.get("sectionId") or "").strip()
            if sid:
                ids.add(sid)
    except Exception:
        logger.exception("practice_section_ids_for_module failed")
        return []
    return sorted(ids)


def evaluate_practice_answers(
    questions_collection: Any,
    *,
    module_id: str,
    section_id: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Grade practice questions for one lesson without persisting quiz results."""
    mid = (module_id or "").strip()
    sid = (section_id or "").strip()
    if not mid or not sid:
        return {"ok": False, "error": "module_id and section_id are required.", "status": 400}

    seed_builtin_questions_if_empty(questions_collection, mid)

    answers = payload.get("answers")
    if not isinstance(answers, list) or not answers:
        return {"ok": False, "error": "answers must be a non-empty list.", "status": 400}

    by_id = _load_question_map(questions_collection, mid)
    results: List[Dict[str, Any]] = []
    correct_count = 0
    graded_n = 0

    for item in answers:
        if not isinstance(item, dict):
            continue
        qid_raw = (item.get("questionId") or "").strip()
        selected = (item.get("selectedOptionId") or "").strip()
        try:
            oid = ObjectId(qid_raw)
        except InvalidId:
            results.append(
                {
                    "questionId": qid_raw,
                    "correct": False,
                    "feedback": "Unknown or invalid question.",
                }
            )
            continue

        key = str(oid)
        doc = by_id.get(key)
        if not doc:
            results.append(
                {
                    "questionId": qid_raw,
                    "correct": False,
                    "feedback": "Question not found in this module.",
                }
            )
            continue
        if (doc.get("questionRole") or "").strip() != "practice":
            results.append(
                {
                    "questionId": key,
                    "correct": False,
                    "feedback": "This question is not a practice item for this lesson.",
                }
            )
            continue
        if (doc.get("sectionId") or "").strip() != sid:
            results.append(
                {
                    "questionId": key,
                    "correct": False,
                    "feedback": "Question does not belong to this lesson.",
                }
            )
            continue

        graded_n += 1
        is_correct, validation_error = _validate_answer(doc, selected)
        if is_correct:
            correct_count += 1

        fb_ok = (doc.get("feedbackCorrect") or "").strip() or "Correct — nice work."
        fb_bad = (doc.get("feedbackIncorrect") or "").strip() or "Not quite — review the material and try again."
        if is_correct:
            feedback = fb_ok
        else:
            feedback = _feedback_with_suggestion(validation_error or fb_bad, doc.get("prompt") or "")

        results.append({"questionId": key, "correct": is_correct, "feedback": feedback})

    if graded_n == 0:
        return {"ok": False, "error": "no valid practice answers to grade.", "status": 400}

    return {
        "ok": True,
        "status": 200,
        "data": {
            "moduleId": mid,
            "sectionId": sid,
            "summary": {
                "graded": graded_n,
                "correct": correct_count,
                "allCorrect": correct_count == graded_n,
            },
            "results": results,
        },
    }


def _load_question_map(questions_collection: Any, module_id: str) -> Dict[str, Dict[str, Any]]:
    mid = (module_id or "").strip()
    out: Dict[str, Dict[str, Any]] = {}
    for doc in questions_collection.find({"moduleId": mid}):
        oid = doc.get("_id")
        if oid is not None:
            out[str(oid)] = doc
    return out


def _feedback_with_suggestion(feedback: str, prompt: str) -> str:
    """Ensure incorrect feedback includes a clear improvement suggestion."""
    text = (feedback or "").strip()

    if "suggestion:" in text.lower():
        return text

    topic = (prompt or "this topic").strip()
    return f"{text} Suggestion: Review {topic} and try again."

def _valid_option_ids(doc: Dict[str, Any]) -> set[str]:
    """Return the valid option ids for a question document."""
    options = doc.get("options") or []
    valid_ids: set[str] = set()

    for opt in options:
        if not isinstance(opt, dict):
            continue

        opt_id = (opt.get("id") or "").strip()
        if opt_id:
            valid_ids.add(opt_id)

    return valid_ids


def _validate_answer(doc: Dict[str, Any], selected: str) -> Tuple[bool, str]:
    """
    Validate a submitted answer.

    Returns:
        tuple:
            bool: whether the submitted answer is correct.
            str: validation error message, empty when validation is normal.
    """
    question_type = (doc.get("type") or "single_choice").strip()

    if question_type != "single_choice":
        return False, "Unsupported question type for validation."

    if not selected:
        return False, "No answer was selected."

    valid_ids = _valid_option_ids(doc)
    if valid_ids and selected not in valid_ids:
        return False, "Selected option is not valid for this question."

    expected = (doc.get("correctOptionId") or "").strip()
    if not expected:
        return False, "Question is missing a configured correct answer."

    return selected == expected, ""



def evaluate_submission(
    questions_collection: Any,
    attempts_collection: Optional[Any],
    quiz_results_collection: Any,
    *,
    user_email: str,
    module_id: str,
    payload: Dict[str, Any],
    progress_collection: Optional[Any] = None,
    user_id: Optional[Any] = None,
    modules_collection: Optional[Any] = None,
) -> Dict[str, Any]:
    mid = (module_id or "").strip()
    section_filter = (payload.get("sectionId") or "").strip()
    if not mid:
        return {"ok": False, "error": "module_id is required.", "status": 400}

    seed_builtin_questions_if_empty(questions_collection, mid)

    answers = payload.get("answers")
    if not isinstance(answers, list):
        return {"ok": False, "error": "answers must be a list.", "status": 400}
    if not answers:
        return {"ok": False, "error": "answers cannot be empty.", "status": 400}

    by_id = _load_question_map(questions_collection, mid)
    email = (user_email or "").strip().lower()
    results: List[Dict[str, Any]] = []
    correct_count = 0
    attempt_docs: List[Dict[str, Any]] = []

    for item in answers:
        if not isinstance(item, dict):
            results.append(
                {
                    "questionId": "",
                    "correct": False,
                    "feedback": "Invalid answer entry.",
                }
            )
            continue
        qid_raw = (item.get("questionId") or "").strip()
        selected = (item.get("selectedOptionId") or "").strip()
        try:
            oid = ObjectId(qid_raw)
        except InvalidId:
            results.append(
                {
                    "questionId": qid_raw,
                    "correct": False,
                    "feedback": "Unknown or invalid question.",
                }
            )
            continue

        key = str(oid)
        doc = by_id.get(key)
        if not doc:
            results.append(
                {
                    "questionId": qid_raw,
                    "correct": False,
                    "feedback": "Question not found in this module.",
                }
            )
            continue

        role = (doc.get("questionRole") or "quiz").strip()
        if role == "practice":
            results.append(
                {
                    "questionId": key,
                    "correct": False,
                    "feedback": "Use practice check for practice questions, not the lesson quiz.",
                }
            )
            continue
        if section_filter and (doc.get("sectionId") or "").strip() != section_filter:
            results.append(
                {
                    "questionId": key,
                    "correct": False,
                    "feedback": "Question does not belong to this lesson.",
                }
            )
            continue

        is_correct, validation_error = _validate_answer(doc, selected)

        if is_correct:
            correct_count += 1

        fb_ok = (doc.get("feedbackCorrect") or "").strip() or "Correct — nice work."
        fb_bad = (doc.get("feedbackIncorrect") or "").strip() or "Not quite — review this topic and try again."

        if is_correct:
            feedback = fb_ok
        else:
            base_feedback = validation_error or fb_bad
            feedback = _feedback_with_suggestion(base_feedback, doc.get("prompt") or "")

        results.append({"questionId": key, "correct": is_correct, "feedback": feedback})
        attempt_docs.append(
            {
                "userEmail": email,
                "moduleId": mid,
                "questionId": oid,
                "selectedOptionId": selected,
                "correct": is_correct,
            }
        )

    graded_n = len(attempt_docs)
    incorrect_n = graded_n - correct_count
    score_percent = round(100 * correct_count / graded_n) if graded_n > 0 else 0

    submission_id: Optional[ObjectId] = None
    batch_time = _utcnow()

    if attempt_docs:
        submission_id = ObjectId()
        batch_time = _utcnow()
        embedded_answers = []
        for doc in attempt_docs:
            doc["submittedAt"] = batch_time
            doc["quizSubmissionId"] = submission_id
            qid = doc.get("questionId")
            embedded_answers.append(
                {
                    "questionId": qid,
                    "selectedOptionId": str(doc.get("selectedOptionId") or ""),
                    "correct": bool(doc.get("correct")),
                    "submittedAt": batch_time,
                }
            )
        if attempts_collection is not None:
            try:
                attempts_collection.insert_many(attempt_docs)
            except Exception as exc:
                logger.exception("evaluate_submission insert_many failed")
                return {
                    "ok": False,
                    "error": "could not save your submission.",
                    "status": 500,
                    "detail": str(exc),
                }

        if section_filter:
            total_in_module = sum(
                1
                for d in by_id.values()
                if (d.get("questionRole") or "quiz") == "quiz"
                and (d.get("sectionId") or "").strip() == section_filter
            )
        else:
            total_in_module = sum(
                1
                for d in by_id.values()
                if (d.get("questionRole") or "quiz") != "practice"
            )
        summary_doc = {
            "_id": submission_id,
            "userEmail": email,
            "moduleId": mid,
            "submittedAt": batch_time,
            "graded": graded_n,
            "correct": correct_count,
            "incorrect": incorrect_n,
            "scorePercent": score_percent,
            "totalInModule": total_in_module or graded_n,
            "answerCount": len(answers),
        }
        if section_filter:
            summary_doc["sectionId"] = section_filter
        summary_doc["answers"] = embedded_answers
        try:
            quiz_results_collection.insert_one(summary_doc)
        except Exception as exc:
            logger.exception("evaluate_submission quiz_results insert_one failed")
            return {
                "ok": False,
                "error": "could not save quiz results.",
                "status": 500,
                "detail": str(exc),
            }
        if progress_collection is not None and user_id is not None:
            try:
                res = progress_collection.update_one(
                    {"userId": user_id, "moduleId": mid},
                    {
                        "$set": {
                            "lastQuizScorePercent": score_percent,
                            "lastQuizSubmittedAt": batch_time,
                        }
                    },
                )
                matched = getattr(res, "matched_count", None)
                if matched == 0 and modules_collection is not None:
                    mod = get_published_module(modules_collection, mid)
                    if mod:
                        first_sid = ""
                        for s in mod.get("sections") or []:
                            first_sid = str(s.get("sectionId") or s.get("id") or "").strip()
                            if first_sid:
                                break
                        if first_sid:
                            upsert_student_section_progress(
                                progress_collection,
                                modules_collection,
                                user_id=user_id,
                                module_id=mid,
                                section_id=first_sid,
                            )
                            progress_collection.update_one(
                                {"userId": user_id, "moduleId": mid},
                                {
                                    "$set": {
                                        "lastQuizScorePercent": score_percent,
                                        "lastQuizSubmittedAt": batch_time,
                                    }
                                },
                            )
            except Exception:
                logger.exception("evaluate_submission learning_progress quiz snapshot failed")

        if (
            graded_n > 0
            and correct_count == graded_n
            and section_filter
            and progress_collection is not None
            and user_id is not None
            and modules_collection is not None
        ):
            try:
                mark_student_section_completed(
                    progress_collection,
                    modules_collection,
                    user_id=user_id,
                    module_id=mid,
                    section_id=section_filter,
                )
            except Exception:
                logger.exception("evaluate_submission mark section completed failed")

    data: Dict[str, Any] = {
        "moduleId": mid,
        "summary": {
            "answerCount": len(answers),
            "graded": graded_n,
            "correct": correct_count,
            "incorrect": incorrect_n,
            "totalInModule": len(by_id),
            "scorePercent": score_percent,
        },
        "results": results,
    }
    if submission_id is not None:
        data["submissionId"] = str(submission_id)
    return {"ok": True, "data": data, "status": 200}


def sanitize_question_for_admin(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Full question shape for admin editors (includes answers and feedback)."""
    oid = doc.get("_id")
    qid = str(oid) if oid is not None else ""
    options = doc.get("options") or []
    safe_options: List[Dict[str, str]] = []
    for opt in options:
        if not isinstance(opt, dict):
            continue
        opt_id = (opt.get("id") or "").strip()
        label = (opt.get("label") or "").strip()
        if opt_id and label:
            safe_options.append({"id": opt_id, "label": label})
    return {
        "id": qid,
        "moduleId": (doc.get("moduleId") or "").strip(),
        "sectionId": (doc.get("sectionId") or "").strip(),
        "questionRole": (doc.get("questionRole") or "quiz").strip(),
        "order": int(doc.get("order") or 0),
        "prompt": (doc.get("prompt") or "").strip(),
        "type": (doc.get("type") or "single_choice").strip(),
        "options": safe_options,
        "correctOptionId": (doc.get("correctOptionId") or "").strip(),
        "feedbackCorrect": (doc.get("feedbackCorrect") or "").strip(),
        "feedbackIncorrect": (doc.get("feedbackIncorrect") or "").strip(),
    }


def list_questions_for_admin(
    questions_collection: Any,
    module_id: str,
) -> Dict[str, Any]:
    """Return all questions for a module without auto-seeding built-ins."""
    mid = (module_id or "").strip()
    if not mid:
        return {"ok": False, "error": "module_id is required.", "status": 400}
    try:
        cursor = questions_collection.find({"moduleId": mid}).sort([("order", 1), ("_id", 1)])
        raw = list(cursor)
    except Exception as exc:
        logger.exception("list_questions_for_admin failed")
        return {"ok": False, "error": "could not load questions.", "status": 500, "detail": str(exc)}

    questions = [sanitize_question_for_admin(d) for d in raw if d.get("prompt")]
    return {"ok": True, "data": {"moduleId": mid, "questions": questions}, "status": 200}


def _normalize_admin_question(
    row: Any,
    *,
    module_id: str,
    order: int,
    valid_section_ids: set[str],
) -> Optional[Dict[str, Any]]:
    if not isinstance(row, dict):
        return None
    prompt = (row.get("prompt") or "").strip()
    if not prompt:
        return None
    section_id = (row.get("sectionId") or "").strip()
    if not section_id or section_id not in valid_section_ids:
        return None
    role = (row.get("questionRole") or "quiz").strip().lower()
    if role not in ("practice", "quiz"):
        return None
    qtype = (row.get("type") or "single_choice").strip()
    if qtype != "single_choice":
        return None
    options_raw = row.get("options")
    if not isinstance(options_raw, list) or len(options_raw) < 2:
        return None
    options: List[Dict[str, str]] = []
    option_ids: set[str] = set()
    for opt in options_raw:
        if not isinstance(opt, dict):
            return None
        opt_id = (opt.get("id") or "").strip()
        label = (opt.get("label") or "").strip()
        if not opt_id or not label or opt_id in option_ids:
            return None
        option_ids.add(opt_id)
        options.append({"id": opt_id, "label": label})
    correct = (row.get("correctOptionId") or "").strip()
    if not correct or correct not in option_ids:
        return None
    return {
        "moduleId": module_id,
        "sectionId": section_id,
        "questionRole": role,
        "order": order,
        "prompt": prompt,
        "type": qtype,
        "options": options,
        "correctOptionId": correct,
        "feedbackCorrect": (row.get("feedbackCorrect") or "").strip(),
        "feedbackIncorrect": (row.get("feedbackIncorrect") or "").strip(),
    }


def replace_questions_for_module(
    questions_collection: Any,
    module_id: str,
    payload: Dict[str, Any],
    *,
    valid_section_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Replace all practice and quiz questions for one module."""
    mid = (module_id or "").strip()
    if not mid:
        return {"ok": False, "error": "module_id is required.", "status": 400}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "payload must be a JSON object.", "status": 400}

    section_ids = {sid.strip() for sid in (valid_section_ids or []) if (sid or "").strip()}
    raw_questions = payload.get("questions")
    if raw_questions is None:
        return {"ok": False, "error": "questions is required.", "status": 400}
    if not isinstance(raw_questions, list):
        return {"ok": False, "error": "questions must be a list.", "status": 400}

    normalized: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_questions):
        doc = _normalize_admin_question(
            row,
            module_id=mid,
            order=idx,
            valid_section_ids=section_ids,
        )
        if doc is None:
            return {
                "ok": False,
                "status": 400,
                "error": (
                    "Each question needs a prompt, lesson, practice or quiz role, "
                    "at least two options, and a valid correct option."
                ),
            }
        normalized.append(doc)

    try:
        questions_collection.delete_many({"moduleId": mid})
        if normalized:
            questions_collection.insert_many(normalized)
    except Exception as exc:
        logger.exception("replace_questions_for_module failed")
        return {"ok": False, "error": "could not save questions.", "status": 500, "detail": str(exc)}

    refreshed = list_questions_for_admin(questions_collection, mid)
    if refreshed.get("ok"):
        questions = refreshed["data"]["questions"]
    else:
        questions = []
    return {"ok": True, "status": 200, "data": {"moduleId": mid, "questions": questions}}

