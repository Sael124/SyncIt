"""Built-in question bank for modules that ship in the app (used if Mongo has none yet)."""

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# Keys must match `module_id` in routes and `moduleId` on stored documents.
BUILTIN_QUESTIONS_BY_MODULE: Dict[str, List[Dict[str, Any]]] = {
    "devops-intro": [
        {
            "moduleId": "devops-intro",
            "order": 0,
            "prompt": "What is the primary goal of DevOps culture?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "To remove testing so releases are faster"},
                {"id": "b", "label": "To align development and operations around fast, reliable delivery"},
                {"id": "c", "label": "To run production only on Fridays"},
            ],
            "correctOptionId": "b",
            "feedbackCorrect": "Correct — shared ownership and feedback loops are central to DevOps.",
            "feedbackIncorrect": "Not quite — DevOps emphasizes collaboration and safe, rapid delivery, not skipping quality. Suggestion: Review the DevOps culture idea of shared ownership and continuous feedback.",
        },
        {
            "moduleId": "devops-intro",
            "order": 1,
            "prompt": "In a typical CI/CD pipeline, which stage usually runs automated tests?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "After production traffic is live only"},
                {"id": "b", "label": "Before merging, often in a dedicated test stage"},
                {"id": "c", "label": "Only when users report bugs"},
            ],
            "correctOptionId": "b",
            "feedbackCorrect": "Correct — tests usually run automatically before promotion.",
            "feedbackIncorrect": "Not quite — automated tests are part of the pipeline before release. Suggestion: Review the CI/CD pipeline stages and focus on where testing happens before promotion.",
        },
        {
            "moduleId": "devops-intro",
            "order": 2,
            "prompt": 'What does a "quality gate" help teams enforce?',
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Minimum standards before a build or release proceeds"},
                {"id": "b", "label": "Maximum number of meetings per sprint"},
                {"id": "c", "label": "Password rotation for dashboards"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — quality gates block progression until checks pass.",
            "feedbackIncorrect": "Not quite — quality gates are about release criteria and automated checks. Suggestion: Review how quality gates stop a build or release until required checks pass.",
        },
    ],
}


def seed_builtin_questions_if_empty(questions_collection: Any, module_id: str) -> None:
    """If this module has no rows yet, insert the built-in set (idempotent)."""
    mid = (module_id or "").strip()
    templates = BUILTIN_QUESTIONS_BY_MODULE.get(mid)
    if not templates:
        return
    try:
        if questions_collection.count_documents({"moduleId": mid}) > 0:
            return
    except Exception as exc:
        logger.warning("seed_builtin_questions_if_empty: count_documents failed: %s", exc)
        return
    try:
        questions_collection.insert_many([dict(doc) for doc in templates])
        logger.info("Seeded built-in questions for module_id=%s", mid)
    except Exception as exc:
        logger.warning(
            "seed_builtin_questions_if_empty: insert_many failed (race or schema): %s", exc
        )

