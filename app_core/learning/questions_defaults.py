"""Built-in question bank: practice + graded quiz per lesson section."""

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# Keys must match `module_id` in routes and `moduleId` on stored documents.
BUILTIN_QUESTIONS_BY_MODULE: Dict[str, List[Dict[str, Any]]] = {
    "syncit-vision": [
        {
            "moduleId": "syncit-vision",
            "sectionId": "vision-problem",
            "questionRole": "practice",
            "order": 0,
            "prompt": "What typically happens right after you push a feature branch?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Open a pull request and run CI checks"},
                {"id": "b", "label": "Delete the repository"},
                {"id": "c", "label": "Skip all testing and deploy to production immediately"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — review and CI come before merge.",
            "feedbackIncorrect": "Review the delivery path: push → PR → CI → merge → deploy.",
        },
        {
            "moduleId": "syncit-vision",
            "sectionId": "vision-problem",
            "questionRole": "quiz",
            "order": 1,
            "prompt": "Why do teams use staging before production?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "To catch integration and config issues in a safe environment"},
                {"id": "b", "label": "To avoid using Git"},
                {"id": "c", "label": "Because production cannot run code"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Staging mirrors production without the same risk.",
        },
        {
            "moduleId": "syncit-vision",
            "sectionId": "vision-product",
            "questionRole": "practice",
            "order": 2,
            "prompt": "What is the main job of CI in the delivery chain?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Automatically build and test each change on the server"},
                {"id": "b", "label": "Replace all code reviews"},
                {"id": "c", "label": "Write application code for developers"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — CI verifies changes in a clean environment.",
            "feedbackIncorrect": "CI runs build and tests; it does not replace review.",
        },
        {
            "moduleId": "syncit-vision",
            "sectionId": "vision-product",
            "questionRole": "quiz",
            "order": 3,
            "prompt": "Git is primarily used to…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Track history and coordinate merges of code"},
                {"id": "b", "label": "Host production websites without builds"},
                {"id": "c", "label": "Run unit tests only"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Git is version control for source history and collaboration.",
        },
        {
            "moduleId": "syncit-vision",
            "sectionId": "vision-personas",
            "questionRole": "practice",
            "order": 4,
            "prompt": "As PR author, when are you truly “done”?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "When review is addressed and CI is green on your branch"},
                {"id": "b", "label": "When code compiles once locally"},
                {"id": "c", "label": "When you close your laptop"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — done includes review and CI.",
            "feedbackIncorrect": "Local compile alone is not team-done.",
        },
        {
            "moduleId": "syncit-vision",
            "sectionId": "vision-personas",
            "questionRole": "quiz",
            "order": 5,
            "prompt": "A reviewer should approve a PR when…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "They trust the change after reading the diff and seeing green CI"},
                {"id": "b", "label": "They did not read the code"},
                {"id": "c", "label": "CI is red but the author is in a hurry"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Approve only after review and passing checks.",
        },
    ],
    "devops-intro": [
        {
            "moduleId": "devops-intro",
            "sectionId": "devops-overview",
            "questionRole": "practice",
            "order": 0,
            "prompt": "What is the primary goal of DevOps culture?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Align dev and ops for fast, reliable delivery"},
                {"id": "b", "label": "Remove all testing to ship faster"},
                {"id": "c", "label": "Deploy only on holidays"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — collaboration and safe speed.",
            "feedbackIncorrect": "DevOps is about shared ownership and quality, not skipping tests.",
        },
        {
            "moduleId": "devops-intro",
            "sectionId": "devops-overview",
            "questionRole": "quiz",
            "order": 1,
            "prompt": "Integrated DevOps learning helps students because…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "They see Git, CI, and deploy as one connected flow"},
                {"id": "b", "label": "They never touch version control"},
                {"id": "c", "label": "Each tool is taught with no relation to others"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Re-read why integrated learning matters.",
        },
        {
            "moduleId": "devops-intro",
            "sectionId": "devops-pipeline",
            "questionRole": "practice",
            "order": 2,
            "prompt": "Which step belongs in a typical delivery workflow?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Branch → commit → pull request → CI checks → merge"},
                {"id": "b", "label": "Edit production directly without Git"},
                {"id": "c", "label": "Skip review and merge broken code"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — that is the standard flow.",
            "feedbackIncorrect": "Review the architecture and workflow section.",
        },
        {
            "moduleId": "devops-intro",
            "sectionId": "devops-pipeline",
            "questionRole": "quiz",
            "order": 3,
            "prompt": "What does CI do after you push a branch?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Build and test the change automatically"},
                {"id": "b", "label": "Delete the repository"},
                {"id": "c", "label": "Email grades to students only"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "CI automates build and test on each change.",
        },
        {
            "moduleId": "devops-intro",
            "sectionId": "devops-release",
            "questionRole": "practice",
            "order": 4,
            "prompt": "What is a quality gate?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "A checkpoint that blocks release until standards are met"},
                {"id": "b", "label": "A maximum number of meetings"},
                {"id": "c", "label": "A password rotation policy only"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Quality gates enforce minimum release criteria.",
        },
        {
            "moduleId": "devops-intro",
            "sectionId": "devops-release",
            "questionRole": "quiz",
            "order": 5,
            "prompt": "Definition of Done usually includes…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Tests passing, review done, integrated through the pipeline"},
                {"id": "b", "label": "Merging without reading code"},
                {"id": "c", "label": "Skipping CI for speed"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "DoD covers tests, review, and pipeline integration.",
        },
    ],
    "git-collab": [
        {
            "moduleId": "git-collab",
            "sectionId": "git-branches",
            "questionRole": "practice",
            "order": 0,
            "prompt": "Which branching practice keeps main healthy?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Short-lived feature branches merged via reviewed PRs"},
                {"id": "b", "label": "Everyone commits directly to production daily"},
                {"id": "c", "label": "One shared folder on USB with no version control"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — branch, review, merge to main.",
            "feedbackIncorrect": "Use feature branches and reviewed merges, not direct-to-prod commits.",
        },
        {
            "moduleId": "git-collab",
            "sectionId": "git-branches",
            "questionRole": "quiz",
            "order": 1,
            "prompt": "A good feature branch name looks like…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "feature/add-login or fix/nav-crash"},
                {"id": "b", "label": "branch1"},
                {"id": "c", "label": "asdfgh"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — names should describe the work.",
            "feedbackIncorrect": "Use meaningful names that explain the change.",
        },
        {
            "moduleId": "git-collab",
            "sectionId": "git-pr",
            "questionRole": "practice",
            "order": 2,
            "prompt": "Why use pull requests?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Enable review and discussion before merge"},
                {"id": "b", "label": "Replace all unit tests"},
                {"id": "c", "label": "Deploy to production without CI"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — PRs add human review.",
            "feedbackIncorrect": "PRs support review; they do not replace tests or CI.",
        },
        {
            "moduleId": "git-collab",
            "sectionId": "git-pr",
            "questionRole": "quiz",
            "order": 3,
            "prompt": "A strong PR description should include…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "What changed, why, and how to test it"},
                {"id": "b", "label": "Only the word 'done'"},
                {"id": "c", "label": "No context at all"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Reviewers need context and test steps.",
        },
        {
            "moduleId": "git-collab",
            "sectionId": "git-merge",
            "questionRole": "practice",
            "order": 4,
            "prompt": "What should you know before Git collaboration simulations?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Basic commit and push"},
                {"id": "b", "label": "Kernel internals only"},
                {"id": "c", "label": "No Git at all"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — basics are assumed.",
            "feedbackIncorrect": "You need basic commit and push skills first.",
        },
        {
            "moduleId": "git-collab",
            "sectionId": "git-merge",
            "questionRole": "quiz",
            "order": 5,
            "prompt": "Protected main typically requires…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "PR, passing checks, and approval before merge"},
                {"id": "b", "label": "Force push anytime"},
                {"id": "c", "label": "No tests ever"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Protection enforces PRs, CI, and reviews.",
        },
    ],
    "cicd-lab": [
        {
            "moduleId": "cicd-lab",
            "sectionId": "cicd-build",
            "questionRole": "practice",
            "order": 0,
            "prompt": "What belongs in the developer lane?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Local dev, Git commits, and unit tests"},
                {"id": "b", "label": "Production monitoring only"},
                {"id": "c", "label": "Manual spreadsheet releases"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — fast feedback starts locally.",
            "feedbackIncorrect": "Developer lane covers coding, commits, and unit tests.",
        },
        {
            "moduleId": "cicd-lab",
            "sectionId": "cicd-build",
            "questionRole": "quiz",
            "order": 1,
            "prompt": "When unit tests fail on your branch, you should…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Fix them before requesting review"},
                {"id": "b", "label": "Merge anyway"},
                {"id": "c", "label": "Delete main"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — fail fast locally and in CI.",
            "feedbackIncorrect": "Broken tests should block the PR.",
        },
        {
            "moduleId": "cicd-lab",
            "sectionId": "cicd-test",
            "questionRole": "practice",
            "order": 2,
            "prompt": "What happens in integration / staging?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Artifacts built, broader tests run, deploy to staging"},
                {"id": "b", "label": "Only marketing site updates"},
                {"id": "c", "label": "All databases deleted"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Staging validates integrated behavior before production.",
        },
        {
            "moduleId": "cicd-lab",
            "sectionId": "cicd-test",
            "questionRole": "quiz",
            "order": 3,
            "prompt": "Smoke tests in staging confirm…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "The app starts and critical paths work"},
                {"id": "b", "label": "Nothing—staging is unused"},
                {"id": "c", "label": "Only font colors"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Smoke tests catch obvious breakage early.",
        },
        {
            "moduleId": "cicd-lab",
            "sectionId": "cicd-release",
            "questionRole": "practice",
            "order": 4,
            "prompt": "Which tool can automate CI/CD steps in this stack?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "GitHub Actions"},
                {"id": "b", "label": "Fax scheduling"},
                {"id": "c", "label": "Manual FTP only"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "GitHub Actions is used for automated pipelines here.",
        },
        {
            "moduleId": "cicd-lab",
            "sectionId": "cicd-release",
            "questionRole": "quiz",
            "order": 5,
            "prompt": "Production deploys should include…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Approval, monitoring, and post-deploy smoke checks"},
                {"id": "b", "label": "No checks at all"},
                {"id": "c", "label": "Anonymous push access"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Production needs control and verification.",
        },
    ],
    "platform-mvp": [
        {
            "moduleId": "platform-mvp",
            "sectionId": "mvp-auth",
            "questionRole": "practice",
            "order": 0,
            "prompt": "Which should you never commit to Git?",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "API keys and real passwords"},
                {"id": "b", "label": "Source code and unit tests"},
                {"id": "c", "label": "CI workflow files"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — secrets stay out of history.",
            "feedbackIncorrect": "Secrets in Git are a security incident.",
        },
        {
            "moduleId": "platform-mvp",
            "sectionId": "mvp-auth",
            "questionRole": "quiz",
            "order": 1,
            "prompt": "A safe pattern for local config is…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Commit `.env.example`; keep real `.env` local only"},
                {"id": "b", "label": "Commit `.env` with production passwords"},
                {"id": "c", "label": "Email secrets to the whole class"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Use placeholders in repo; real values only locally/CI.",
        },
        {
            "moduleId": "platform-mvp",
            "sectionId": "mvp-learning",
            "questionRole": "practice",
            "order": 2,
            "prompt": "When CI fails, you should first…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Find the first real error in the failed job log"},
                {"id": "b", "label": "Merge anyway to save time"},
                {"id": "c", "label": "Delete the repository"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct — read logs from the first failure.",
            "feedbackIncorrect": "Fix the root error shown in CI logs.",
        },
        {
            "moduleId": "platform-mvp",
            "sectionId": "mvp-learning",
            "questionRole": "quiz",
            "order": 3,
            "prompt": "After fixing a CI failure you should…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Commit and push so CI runs again on your branch"},
                {"id": "b", "label": "Never push again"},
                {"id": "c", "label": "Disable all tests permanently"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Push the fix; CI re-runs automatically.",
        },
        {
            "moduleId": "platform-mvp",
            "sectionId": "mvp-progress",
            "questionRole": "practice",
            "order": 4,
            "prompt": "Staging is mainly for…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Pre-production testing and demos in a production-like setup"},
                {"id": "b", "label": "Storing Git history"},
                {"id": "c", "label": "Writing code on your laptop only"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Staging validates before real users.",
        },
        {
            "moduleId": "platform-mvp",
            "sectionId": "mvp-progress",
            "questionRole": "quiz",
            "order": 5,
            "prompt": "If staging fails but local works, check first…",
            "type": "single_choice",
            "options": [
                {"id": "a", "label": "Environment variables and config differences"},
                {"id": "b", "label": "Whether Git is installed"},
                {"id": "c", "label": "Your monitor brightness"},
            ],
            "correctOptionId": "a",
            "feedbackCorrect": "Correct.",
            "feedbackIncorrect": "Config mismatch is the usual cause.",
        },
    ],
}


def _builtin_question_key(doc: Dict[str, Any]) -> tuple:
    """Stable identity for built-in rows: section + role + order within a module."""
    return (
        str(doc.get("sectionId") or "").strip(),
        (doc.get("questionRole") or "quiz").strip(),
        int(doc.get("order") if doc.get("order") is not None else -1),
    )


def ensure_builtin_questions(questions_collection: Any, module_id: str) -> int:
    """Insert missing built-in practice/quiz rows for one module (idempotent repair)."""
    mid = (module_id or "").strip()
    templates = BUILTIN_QUESTIONS_BY_MODULE.get(mid)
    if not templates or not mid:
        return 0
    try:
        existing_docs = list(questions_collection.find({"moduleId": mid}))
    except Exception as exc:
        logger.warning("ensure_builtin_questions: find failed for %s: %s", mid, exc)
        return 0

    if not existing_docs:
        try:
            questions_collection.insert_many([dict(doc) for doc in templates])
            logger.info("Seeded built-in questions for module_id=%s", mid)
            return len(templates)
        except Exception as exc:
            logger.warning(
                "ensure_builtin_questions: insert_many failed (race or schema): %s", exc
            )
            return 0

    existing_keys = {_builtin_question_key(doc) for doc in existing_docs}
    missing = [dict(doc) for doc in templates if _builtin_question_key(doc) not in existing_keys]
    if not missing:
        return 0
    try:
        questions_collection.insert_many(missing)
        logger.info(
            "Backfilled %s built-in question(s) for module_id=%s",
            len(missing),
            mid,
        )
        return len(missing)
    except Exception as exc:
        logger.warning("ensure_builtin_questions: backfill insert_many failed: %s", exc)
        return 0


def seed_builtin_questions_if_empty(questions_collection: Any, module_id: str) -> None:
    """Ensure built-in practice/quiz rows exist for this module (idempotent)."""
    ensure_builtin_questions(questions_collection, module_id)


def seed_all_builtin_learning_questions(
    questions_collection: Any,
    *,
    refresh: bool = False,
) -> Dict[str, int]:
    """Seed built-in quiz questions for every module. Returns counts per moduleId."""
    counts: Dict[str, int] = {}
    for mid, templates in BUILTIN_QUESTIONS_BY_MODULE.items():
        if not templates:
            continue
        try:
            existing = questions_collection.count_documents({"moduleId": mid})
        except Exception as exc:
            logger.warning("seed_all_builtin_learning_questions count failed for %s: %s", mid, exc)
            continue
        if existing > 0 and refresh:
            questions_collection.delete_many({"moduleId": mid})
            try:
                questions_collection.insert_many([dict(doc) for doc in templates])
                counts[mid] = len(templates)
                logger.info(
                    "Refreshed %s built-in question(s) for module_id=%s",
                    len(templates),
                    mid,
                )
            except Exception as exc:
                logger.warning(
                    "seed_all_builtin_learning_questions refresh insert failed for %s: %s",
                    mid,
                    exc,
                )
            continue
        if existing > 0 and not refresh:
            added = ensure_builtin_questions(questions_collection, mid)
            try:
                counts[mid] = questions_collection.count_documents({"moduleId": mid})
            except Exception:
                counts[mid] = existing + added
            continue
        try:
            questions_collection.insert_many([dict(doc) for doc in templates])
            counts[mid] = len(templates)
            logger.info("Seeded %s built-in question(s) for module_id=%s", len(templates), mid)
        except Exception as exc:
            logger.warning("seed_all_builtin_learning_questions insert failed for %s: %s", mid, exc)
    return counts
