"""Default CI/CD simulation learning content, quiz, and settings."""

from __future__ import annotations

from typing import Any, Dict, List

CICD_SIMULATION_CONTENT_KEY = "default"

PIPELINE_STAGE_ORDER: List[str] = ["setup", "build", "test", "package", "deploy"]

DEFAULT_CICD_SIMULATION_SETTINGS: Dict[str, Any] = {
    "quizPassCount": 6,
    "quizTotalCount": 8,
    "orderInstructions": (
        "Drag the stages into the correct pipeline order, or use the arrow buttons on mobile. "
        "When every link turns green, you will unlock the next step."
    ),
    "orderHintIncorrect": (
        "Not quite — remember: prepare the runner first, then build, test, package, and deploy last."
    ),
    "orderSuccessMessage": "Correct pipeline order! You can run the simulation.",
    "runIntro": (
        "Watch each stage run in real time. Try different speeds or inject a failure to see how a red pipeline behaves."
    ),
    "recommendedLabNote": (
        "Recommended: complete the CI/CD pipeline lab module before running the simulation."
    ),
    "recommendedLabHref": "/learning-modules",
}

DEFAULT_CICD_SIMULATION_OVERVIEW: Dict[str, Any] = {
    "title": "Pipeline stages at a glance",
    "intro": "A typical CI/CD pipeline moves code from a clean runner to production in five stages.",
    "startLabel": "Start learning",
}

DEFAULT_CICD_SIMULATION_LEARN_CARDS: List[Dict[str, Any]] = [
    {
        "stageId": "setup",
        "name": "Setup",
        "overviewLine": "Get code and dependencies on the CI runner.",
        "whatItDoes": (
            "The CI runner starts empty. It clones your repository and installs dependencies "
            "(for example pip install or npm ci) so later stages have everything they need."
        ),
        "whyItMatters": (
            "If checkout or install fails, nothing else can run — there is no code or environment to build or test."
        ),
        "runsHere": [
            "Clone repository from Git",
            "Install language runtime and packages",
            "Verify dependency lock files resolve",
        ],
        "passCriteria": "Repository checked out and dependencies installed successfully.",
        "failCriteria": "Missing branch, auth error, or dependency install failure.",
    },
    {
        "stageId": "build",
        "name": "Build",
        "overviewLine": "Compile the project and run quick quality gates.",
        "whatItDoes": (
            "Build proves the project compiles or validates on a clean machine. "
            "Teams often run lint or format checks here before heavier tests."
        ),
        "whyItMatters": (
            "A broken build wastes time downstream. Catch syntax and style problems early."
        ),
        "runsHere": [
            "Lint / format checks",
            "Compile or syntax validation",
            "Static asset or config verification",
        ],
        "passCriteria": "Project builds and quality gates pass.",
        "failCriteria": "Compile error, lint failure, or missing required files.",
    },
    {
        "stageId": "test",
        "name": "Test",
        "overviewLine": "Automated tests prove the change did not break existing behavior.",
        "whatItDoes": (
            "The Test stage runs automated checks at increasing scope — from isolated unit tests "
            "to integration tests that exercise several parts together."
        ),
        "whyItMatters": (
            "Tests are your safety net before creating something you would deploy. "
            "Failing here should stop the pipeline."
        ),
        "runsHere": [
            "Unit tests — one module or function in isolation",
            "Integration tests — app + database or multiple services together",
        ],
        "testTypes": [
            {
                "name": "Unit tests",
                "description": "Fast checks on a single piece of code. Catch regressions early.",
            },
            {
                "name": "Integration tests",
                "description": "Verify components work together — issues unit tests often miss.",
            },
        ],
        "passCriteria": "All automated tests in this stage pass.",
        "failCriteria": "Any test failure or unreachable test environment.",
    },
    {
        "stageId": "package",
        "name": "Package",
        "overviewLine": "Create a deployable artifact from verified code.",
        "whatItDoes": (
            "Packaging produces a stable artifact — Docker image, zip bundle, or binary — "
            "that deployment tools can promote to staging or production."
        ),
        "whyItMatters": (
            "Deploy should not copy raw repo files. You ship the same artifact that passed all gates."
        ),
        "runsHere": [
            "Build Docker image or release bundle",
            "Tag version and push to registry or artifact store",
        ],
        "passCriteria": "Artifact created and stored successfully.",
        "failCriteria": "Build/push failure or missing files in the bundle.",
    },
    {
        "stageId": "deploy",
        "name": "Deploy",
        "overviewLine": "Release to staging, verify, then production.",
        "whatItDoes": (
            "Deploy promotes the artifact to environments users can reach. "
            "Staging is a dress rehearsal; production serves real users after approval."
        ),
        "whyItMatters": (
            "Runtime and configuration issues appear here. Smoke checks confirm the app is alive after rollout."
        ),
        "runsHere": [
            "Deploy to staging environment",
            "Smoke tests — health endpoints and critical routes",
            "Promote to production after approval",
        ],
        "deploySubSteps": [
            {
                "name": "Staging",
                "description": "Safe environment that mirrors production.",
            },
            {
                "name": "Smoke tests",
                "description": "Quick checks that the app starts and key paths respond.",
            },
            {
                "name": "Production",
                "description": "Live environment — pipeline fails if health checks fail.",
            },
        ],
        "passCriteria": "Staging healthy, smoke tests pass, production rollout succeeds.",
        "failCriteria": "Rollout timeout, failed health check, or missing secrets.",
    },
]

DEFAULT_CICD_SIMULATION_QUIZ: List[Dict[str, Any]] = [
    {
        "id": "q1",
        "order": 0,
        "stageId": "setup",
        "prompt": "Your teammate pushes code, but CI fails immediately on the first stage. What most likely went wrong?",
        "options": [
            {"id": "a", "label": "Production users reported a bug"},
            {"id": "b", "label": "The runner could not get the code or install dependencies"},
            {"id": "c", "label": "The Docker image was promoted to production"},
            {"id": "d", "label": "Integration tests passed locally yesterday"},
        ],
        "correctOptionId": "b",
        "feedbackCorrect": "Correct — Setup must succeed before any later stage runs.",
        "feedbackIncorrect": "The first stage prepares the runner: checkout and install dependencies.",
    },
    {
        "id": "q2",
        "order": 1,
        "stageId": "build",
        "prompt": "Which statement about the Build stage is NOT true?",
        "options": [
            {"id": "a", "label": "It often includes compile or syntax checks"},
            {"id": "b", "label": "It can include lint or style gates"},
            {"id": "c", "label": "It deploys the app to real users"},
            {"id": "d", "label": "It runs before packaging a release artifact"},
        ],
        "correctOptionId": "c",
        "feedbackCorrect": "Correct — deployment happens in the Deploy stage, not Build.",
        "feedbackIncorrect": "Build validates the project; it does not serve production users.",
    },
    {
        "id": "q3",
        "order": 2,
        "stageId": "test",
        "prompt": "Unit tests are different from integration tests because unit tests…",
        "options": [
            {"id": "a", "label": "Always need a live production database"},
            {"id": "b", "label": "Focus on one piece of code in isolation, usually faster"},
            {"id": "c", "label": "Replace the need for any Build stage"},
            {"id": "d", "label": "Only run after production deploy"},
        ],
        "correctOptionId": "b",
        "feedbackCorrect": "Correct — unit tests are fast and scoped to small units of code.",
        "feedbackIncorrect": "Unit tests check isolated behavior; integration tests combine components.",
    },
    {
        "id": "q4",
        "order": 3,
        "stageId": "test",
        "prompt": "Unit tests all pass, but integration tests fail on CI. What does that suggest?",
        "options": [
            {"id": "a", "label": "Git is no longer needed on the project"},
            {"id": "b", "label": "Parts of the system may not work together (e.g. app + database)"},
            {"id": "c", "label": "The Build stage should be removed"},
            {"id": "d", "label": "Package and Deploy can safely be skipped"},
        ],
        "correctOptionId": "b",
        "feedbackCorrect": "Correct — integration failures often mean cross-component issues.",
        "feedbackIncorrect": "Integration tests catch problems between connected parts of the system.",
    },
    {
        "id": "q5",
        "order": 4,
        "stageId": "test",
        "prompt": "Why does the pipeline include a Test stage before Package?",
        "options": [
            {"id": "a", "label": "To avoid using version control"},
            {"id": "b", "label": "To catch regressions before creating something you would deploy"},
            {"id": "c", "label": "So developers never run tests locally"},
            {"id": "d", "label": "Because staging environments do not exist"},
        ],
        "correctOptionId": "b",
        "feedbackCorrect": "Correct — test before you ship an artifact.",
        "feedbackIncorrect": "The Test stage protects quality before packaging and deploy.",
    },
    {
        "id": "q6",
        "order": 5,
        "stageId": "package",
        "prompt": "If the pipeline skips Package and deploys straight from the raw repository, what risk increases?",
        "options": [
            {"id": "a", "label": "Faster feedback with no downside"},
            {"id": "b", "label": "You may deploy unverified or inconsistent builds"},
            {"id": "c", "label": "Unit tests become unnecessary"},
            {"id": "d", "label": "Setup takes longer on every run"},
        ],
        "correctOptionId": "b",
        "feedbackCorrect": "Correct — artifacts represent a verified, repeatable build.",
        "feedbackIncorrect": "Packaging ensures you deploy what passed all earlier gates.",
    },
    {
        "id": "q7",
        "order": 6,
        "stageId": "deploy",
        "prompt": "Why deploy to staging before production?",
        "options": [
            {"id": "a", "label": "Staging is only for marketing pages"},
            {"id": "b", "label": "To catch config and runtime issues before real users are affected"},
            {"id": "c", "label": "Because smoke tests replace all unit tests"},
            {"id": "d", "label": "To skip the Test stage entirely"},
        ],
        "correctOptionId": "b",
        "feedbackCorrect": "Correct — staging is a safe rehearsal environment.",
        "feedbackIncorrect": "Staging catches environment-specific problems before production.",
    },
    {
        "id": "q8",
        "order": 7,
        "stageId": "deploy",
        "prompt": "After staging deploy, smoke tests fail (health check returns 500). What should happen next?",
        "options": [
            {"id": "a", "label": "Stop the pipeline — do not promote to production"},
            {"id": "b", "label": "Promote to production anyway to save time"},
            {"id": "c", "label": "Delete the Git repository"},
            {"id": "d", "label": "Skip Setup on the next run"},
        ],
        "correctOptionId": "a",
        "feedbackCorrect": "Correct — failed smoke tests mean the app is not healthy.",
        "feedbackIncorrect": "Do not promote to production when smoke or health checks fail.",
    },
]


def build_default_cicd_simulation_content() -> Dict[str, Any]:
    """Return the full default content document for seeding or fallback."""
    return {
        "contentKey": CICD_SIMULATION_CONTENT_KEY,
        "overview": dict(DEFAULT_CICD_SIMULATION_OVERVIEW),
        "settings": dict(DEFAULT_CICD_SIMULATION_SETTINGS),
        "learnCards": [dict(c) for c in DEFAULT_CICD_SIMULATION_LEARN_CARDS],
        "quizQuestions": [dict(q) for q in DEFAULT_CICD_SIMULATION_QUIZ],
        "stageOrder": list(PIPELINE_STAGE_ORDER),
    }
