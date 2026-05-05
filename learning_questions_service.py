import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from bson.errors import InvalidId

from learning_questions_defaults import seed_builtin_questions_if_empty

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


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
    return {
        "id": qid,
        "moduleId": (doc.get("moduleId") or "").strip(),
        "order": int(doc.get("order") or 0),
        "prompt": (doc.get("prompt") or "").strip(),
        "type": (doc.get("type") or "single_choice").strip(),
        "options": safe_options,
    }


def list_questions_for_module(questions_collection: Any, module_id: str) -> Dict[str, Any]:
    mid = (module_id or "").strip()
    if not mid:
        return {"ok": False, "error": "module_id is required.", "status": 400}
    try:
        seed_builtin_questions_if_empty(questions_collection, mid)
        cursor = questions_collection.find({"moduleId": mid}).sort([("order", 1), ("_id", 1)])
        raw = list(cursor)
    except Exception as exc:
        logger.exception("list_questions_for_module failed")
        return {"ok": False, "error": "could not load questions.", "status": 500, "detail": str(exc)}

    questions = [sanitize_question(d) for d in raw if d.get("prompt")]
    return {"ok": True, "data": {"moduleId": mid, "questions": questions}, "status": 200}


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

def evaluate_submission(
    questions_collection: Any,
    attempts_collection: Any,
    *,
    user_email: str,
    module_id: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    mid = (module_id or "").strip()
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

        expected = (doc.get("correctOptionId") or "").strip()
        is_correct = bool(selected and expected and selected == expected)
        if is_correct:
            correct_count += 1
        fb_ok = (doc.get("feedbackCorrect") or "").strip() or "Correct — nice work."
        fb_bad = (doc.get("feedbackIncorrect") or "").strip() or "Not quite — review this topic and try again."

        if is_correct:
            feedback = fb_ok
        else:
            feedback = _feedback_with_suggestion(fb_bad, doc.get("prompt") or "")

        results.append({"questionId": key, "correct": is_correct, "feedback": feedback})
        attempt_docs.append(
            {
                "userEmail": email,
                "moduleId": mid,
                "questionId": oid,
                "selectedOptionId": selected,
                "correct": is_correct,
                "submittedAt": _utcnow(),
            }
        )

    if attempt_docs:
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

    data = {
        "moduleId": mid,
        "summary": {
            "answerCount": len(answers),
            "graded": len(attempt_docs),
            "correct": correct_count,
            "totalInModule": len(by_id),
        },
        "results": results,
    }
    return {"ok": True, "data": data, "status": 200}
