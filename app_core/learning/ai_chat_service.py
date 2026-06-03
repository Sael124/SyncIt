"""AI chat assistant service.

Rule-based assistant that answers questions about DevOps, CI/CD, Git,
testing, and the SyncIt platform.  Designed so a real LLM backend
(OpenAI, Gemini, etc.) can replace ``get_chat_response`` later without
changing the API contract.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

_TOPIC_RESPONSES: List[Dict[str, Any]] = [
    {
        "keywords": ["ci/cd", "cicd", "continuous integration", "continuous delivery", "continuous deployment"],
        "response": (
            "CI/CD stands for Continuous Integration and Continuous Delivery (or Deployment).\n\n"
            "**Continuous Integration (CI)** means every developer merges code to a shared branch frequently, "
            "and an automated build + test pipeline runs on every push. This catches bugs early.\n\n"
            "**Continuous Delivery (CD)** extends CI by automatically preparing releases that *could* be deployed "
            "at any time. **Continuous Deployment** goes further — every change that passes the pipeline is "
            "automatically deployed to production.\n\n"
            "Key stages: Code → Build → Test → Release → Deploy → Monitor."
        ),
    },
    {
        "keywords": ["pipeline", "stages", "pipeline stages"],
        "response": (
            "A typical CI/CD pipeline has these stages:\n\n"
            "1. **Checkout** — clone the repo and switch to the correct branch.\n"
            "2. **Install** — install project dependencies.\n"
            "3. **Lint** — run static analysis and code formatting checks.\n"
            "4. **Unit Tests** — test individual functions/modules in isolation.\n"
            "5. **Build** — create a deployable artifact (Docker image, binary, etc.).\n"
            "6. **Integration Tests** — test components working together.\n"
            "7. **Deploy to Staging** — push to a pre-production environment.\n"
            "8. **Smoke Tests** — quick health checks on the deployed app.\n"
            "9. **Deploy to Production** — promote to the live environment.\n\n"
            "If any stage fails, the pipeline stops and the team investigates."
        ),
    },
    {
        "keywords": ["git", "version control", "branch", "branching"],
        "response": (
            "Git is a distributed version control system. Key concepts:\n\n"
            "- **Repository** — the project folder tracked by Git.\n"
            "- **Branch** — an independent line of development. Use `main` for stable code "
            "and feature branches for new work.\n"
            "- **Commit** — a snapshot of your changes with a message explaining what changed.\n"
            "- **Push** — upload your commits to the remote (e.g., GitHub).\n"
            "- **Pull Request (PR)** — a proposal to merge your branch into main. "
            "Teammates review, CI runs, and then it merges.\n\n"
            "Best practice: keep branches short-lived, commit often, and always pull latest main before branching."
        ),
    },
    {
        "keywords": ["pull request", "pr", "code review", "merge"],
        "response": (
            "A Pull Request (PR) is how you propose merging your feature branch into main.\n\n"
            "**Good PR habits:**\n"
            "- Write a clear title and description (what changed, why, how to test).\n"
            "- Keep PRs small — easier to review.\n"
            "- Wait for CI to pass before requesting review.\n"
            "- Respond to reviewer comments promptly.\n"
            "- Don't merge with failing checks.\n\n"
            "**As a reviewer:**\n"
            "- Read the diff carefully, not just the title.\n"
            "- Be specific in your feedback.\n"
            "- Approve only when you'd trust the code in production."
        ),
    },
    {
        "keywords": ["test", "testing", "unit test", "integration test"],
        "response": (
            "Testing is essential in CI/CD:\n\n"
            "**Unit Tests** — test one function or module in isolation. Fast and cheap to run. "
            "Example: does `calculate_total()` return the right value?\n\n"
            "**Integration Tests** — test multiple components together (app + database, APIs). "
            "Slower but catch issues unit tests miss.\n\n"
            "**Smoke Tests** — quick checks that the app starts and critical routes respond.\n\n"
            "**End-to-End Tests** — simulate real user flows (click buttons, fill forms, etc.).\n\n"
            "Run tests locally before pushing. If CI fails, read the first error message and reproduce locally."
        ),
    },
    {
        "keywords": ["docker", "container", "image", "dockerfile"],
        "response": (
            "Docker packages your app and its dependencies into a **container** — a lightweight, "
            "portable environment that runs the same everywhere.\n\n"
            "Key concepts:\n"
            "- **Dockerfile** — instructions to build an image (FROM, COPY, RUN, CMD).\n"
            "- **Image** — a read-only template built from a Dockerfile.\n"
            "- **Container** — a running instance of an image.\n"
            "- **Registry** — where images are stored (Docker Hub, GitHub Container Registry).\n\n"
            "In CI/CD, Docker ensures the build environment is identical in development, CI, staging, "
            "and production. No more 'works on my machine' problems."
        ),
    },
    {
        "keywords": ["deploy", "deployment", "staging", "production"],
        "response": (
            "Deployment moves your built application to an environment users can access.\n\n"
            "**Environments:**\n"
            "- **Local** — your development machine.\n"
            "- **Staging** — mirrors production, used for final testing before go-live.\n"
            "- **Production** — the live environment real users interact with.\n\n"
            "**Best practices:**\n"
            "- Always deploy from main (never random feature branches).\n"
            "- Run smoke tests immediately after deploying.\n"
            "- Have a rollback plan in case something goes wrong.\n"
            "- Monitor logs and errors after deployment.\n"
            "- Never deploy on Friday afternoon before a deadline!"
        ),
    },
    {
        "keywords": ["github actions", "workflow", "yaml", "yml"],
        "response": (
            "GitHub Actions is a CI/CD platform built into GitHub.\n\n"
            "**Key concepts:**\n"
            "- **Workflow** — defined in `.github/workflows/*.yml`. Triggers on events like push or PR.\n"
            "- **Job** — a set of steps that run on a runner (virtual machine).\n"
            "- **Step** — a single task (run a command, use an action).\n"
            "- **Action** — a reusable unit (e.g., `actions/checkout`, `actions/setup-python`).\n\n"
            "Example workflow structure:\n"
            "```yaml\non: push\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@v4\n      - run: npm install\n      - run: npm test\n```"
        ),
    },
    {
        "keywords": ["devops", "culture", "mindset"],
        "response": (
            "DevOps is a **culture and set of practices** that bridges Development and Operations.\n\n"
            "Core principles:\n"
            "- **Collaboration** — developers and operations share responsibility.\n"
            "- **Automation** — automate builds, tests, deployments, and monitoring.\n"
            "- **Continuous Improvement** — learn from failures, iterate on processes.\n"
            "- **Fast Feedback** — small, frequent releases with quick feedback loops.\n"
            "- **Shared Ownership** — if you build it, you help run it.\n\n"
            "For students: DevOps means your code isn't 'done' when it compiles — it's done when "
            "it's reviewed, tested, merged, deployed, and monitored."
        ),
    },
    {
        "keywords": ["environment variable", "env", "secret", "config"],
        "response": (
            "Environment variables store configuration that changes between environments.\n\n"
            "**Why use them:**\n"
            "- Keep secrets (API keys, passwords) out of your code and Git history.\n"
            "- Same code runs in dev, staging, and production with different configs.\n\n"
            "**Best practices:**\n"
            "- Create a `.env.example` with placeholder values (commit this).\n"
            "- Never commit `.env` files with real credentials.\n"
            "- In CI, use the platform's secrets manager (GitHub Secrets, etc.).\n"
            "- If you accidentally push a secret, rotate it immediately — Git history is permanent."
        ),
    },
    {
        "keywords": ["rollback", "revert", "undo", "fix"],
        "response": (
            "When a deployment goes wrong, you need to **rollback** quickly.\n\n"
            "**Strategies:**\n"
            "- **Git Revert** — create a new commit that undoes the problematic change. Safe and trackable.\n"
            "- **Redeploy Previous Version** — deploy the last known good build/image.\n"
            "- **Feature Flags** — disable the broken feature without redeploying.\n\n"
            "**Steps when production breaks:**\n"
            "1. Don't panic — assess the impact.\n"
            "2. Rollback to the previous version.\n"
            "3. Investigate the root cause.\n"
            "4. Fix, test, and re-deploy through the full pipeline.\n"
            "5. Write a post-mortem to prevent repeats."
        ),
    },
    {
        "keywords": ["lint", "linter", "format", "style", "ruff", "black", "eslint"],
        "response": (
            "Linters analyze your code for style issues, potential bugs, and formatting problems.\n\n"
            "**Common linters:**\n"
            "- **Python:** ruff, flake8, black (formatter), mypy (type checker)\n"
            "- **JavaScript:** ESLint, Prettier (formatter)\n\n"
            "**Why lint in CI?**\n"
            "- Enforces consistent code style across the whole team.\n"
            "- Catches simple bugs (unused imports, undefined variables) before tests run.\n"
            "- Auto-fixable: most linters have a `--fix` flag.\n\n"
            "Tip: run the linter locally before pushing — same command CI uses. "
            "Fix lint errors before asking for code review."
        ),
    },
    {
        "keywords": ["syncit", "platform", "this app", "this site"],
        "response": (
            "SyncIt is a learning platform for DevOps and CI/CD education.\n\n"
            "**Features:**\n"
            "- Learning modules covering Git, CI/CD, DevOps fundamentals, and more.\n"
            "- Practice questions and quizzes for each lesson.\n"
            "- CI/CD pipeline simulation — run a virtual pipeline and see stages pass or fail.\n"
            "- Progress tracking and quiz results.\n"
            "- Course enrollment and notifications.\n\n"
            "Navigate using the sidebar: Dashboard, My Learning, Available Courses, and Quiz Results."
        ),
    },
    {
        "keywords": ["simulation", "simulate", "run pipeline", "pipeline simulation"],
        "response": (
            "The CI/CD Simulation lets you run a virtual pipeline and see what happens at each stage.\n\n"
            "**How to use it:**\n"
            "1. Go to **CI/CD Simulation** from your dashboard.\n"
            "2. Choose a speed (Fast, Normal, or Slow).\n"
            "3. Optionally inject a failure at a specific stage to see what happens when things break.\n"
            "4. Click **Run Pipeline** and watch the stages execute in real time.\n"
            "5. After it finishes, read the **feedback section** for hints on what went wrong and how to investigate.\n\n"
            "Try running it with different failure points to understand each stage's purpose!"
        ),
    },
    {
        "keywords": ["hello", "hi", "hey", "help", "what can you do"],
        "response": (
            "Hi! I'm the SyncIt AI assistant. I can help you with:\n\n"
            "- **DevOps concepts** — CI/CD, pipelines, deployment strategies\n"
            "- **Git & collaboration** — branching, pull requests, merge conflicts\n"
            "- **Testing** — unit tests, integration tests, debugging CI failures\n"
            "- **Tools** — Docker, GitHub Actions, linters\n"
            "- **SyncIt platform** — how to use modules, simulations, and quizzes\n\n"
            "Just type your question and I'll do my best to help!"
        ),
    },
]

_FALLBACK_RESPONSE = (
    "I'm not sure about that specific topic yet, but I can help with:\n\n"
    "- CI/CD pipelines and stages\n"
    "- Git branching, pull requests, and merging\n"
    "- Testing strategies (unit, integration, smoke)\n"
    "- Docker and containerization\n"
    "- GitHub Actions workflows\n"
    "- DevOps culture and best practices\n"
    "- Deployment and rollback strategies\n"
    "- The SyncIt platform and pipeline simulation\n\n"
    "Try asking about one of these topics!"
)


def get_chat_response(message: str, *, history: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    """Return a chat response for the given user message.

    This is the single function to replace with an LLM call later.
    The contract is:
        Input:  message (str), optional conversation history
        Output: {"reply": str, "source": "rule-based" | "openai" | ...}
    """
    text = (message or "").strip()
    if not text:
        return {"reply": "Please type a question and I'll try to help!", "source": "rule-based"}

    lower = text.lower()
    lower_words = set(re.findall(r"[a-z0-9/]+", lower))

    best_match: Optional[Dict[str, Any]] = None
    best_score = 0

    for topic in _TOPIC_RESPONSES:
        score = 0
        for kw in topic["keywords"]:
            kw_lower = kw.lower()
            if kw_lower in lower:
                score += len(kw_lower)
            elif kw_lower in lower_words:
                score += len(kw_lower) * 0.5
        if score > best_score:
            best_score = score
            best_match = topic

    if best_match and best_score >= 2:
        return {"reply": best_match["response"], "source": "rule-based"}

    return {"reply": _FALLBACK_RESPONSE, "source": "rule-based"}
