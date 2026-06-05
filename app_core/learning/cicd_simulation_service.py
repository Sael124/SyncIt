"""CI/CD pipeline simulation service.

Generates a deterministic sequence of pipeline stages that mimic a real
CI/CD workflow.  Each stage yields a dict suitable for SSE streaming to the
browser so the student sees build → test → deploy progress in real time.
"""

from __future__ import annotations

import json
import random
import time
from typing import Any, Dict, Generator, List, Optional

PIPELINE_STAGES: List[Dict[str, Any]] = [
    {
        "id": "checkout",
        "name": "Checkout code",
        "description": "Clone repository and switch to feature branch.",
        "duration": 1.2,
        "logs": [
            "git clone https://github.com/team/project.git",
            "Cloning into 'project'...",
            "Receiving objects: 100% (1842/1842), done.",
            "git checkout feature/login-page",
            "Switched to branch 'feature/login-page'",
        ],
    },
    {
        "id": "install",
        "name": "Install dependencies",
        "description": "Install project packages from lock file.",
        "duration": 2.0,
        "logs": [
            "pip install -r requirements.txt",
            "Collecting flask==3.1.1",
            "Collecting pymongo==4.12.1",
            "Collecting pytest==8.3.5",
            "Installing collected packages... done.",
            "Successfully installed 42 packages",
        ],
    },
    {
        "id": "lint",
        "name": "Lint & format check",
        "description": "Run static analysis to enforce code style.",
        "duration": 1.0,
        "logs": [
            "ruff check . --select E,W,F",
            "All checks passed!",
            "black --check .",
            "All done! ✓ 38 files would be left unchanged.",
        ],
    },
    {
        "id": "unit-tests",
        "name": "Unit tests",
        "description": "Run isolated unit tests for each module.",
        "duration": 2.5,
        "logs": [
            "pytest tests/unit/ -v --tb=short",
            "tests/unit/test_auth.py::test_login_valid PASSED",
            "tests/unit/test_auth.py::test_login_wrong_password PASSED",
            "tests/unit/test_api.py::test_health_endpoint PASSED",
            "tests/unit/test_modules.py::test_list_published PASSED",
            "tests/unit/test_modules.py::test_create_module PASSED",
            "============ 18 passed in 2.4s ============",
        ],
    },
    {
        "id": "build",
        "name": "Build artifact",
        "description": "Package the application into a deployable artifact.",
        "duration": 1.8,
        "logs": [
            "docker build -t project:ci-build .",
            "Step 1/8 : FROM python:3.12-slim",
            "Step 2/8 : WORKDIR /app",
            "Step 3/8 : COPY requirements.txt .",
            "Step 4/8 : RUN pip install -r requirements.txt",
            "Step 5/8 : COPY . .",
            "Step 6/8 : EXPOSE 5000",
            "Step 7/8 : HEALTHCHECK CMD curl -f http://localhost:5000/health",
            "Step 8/8 : CMD [\"gunicorn\", \"main:app\"]",
            "Successfully built a1b2c3d4e5f6",
            "Successfully tagged project:ci-build",
        ],
    },
    {
        "id": "integration-tests",
        "name": "Integration tests",
        "description": "Test components together with a real database.",
        "duration": 3.0,
        "logs": [
            "pytest tests/integration/ -v --tb=short",
            "tests/integration/test_rbac.py::test_admin_access PASSED",
            "tests/integration/test_rbac.py::test_student_denied PASSED",
            "tests/integration/test_schema.py::test_collections_exist PASSED",
            "tests/integration/test_auth_session.py::test_full_login_flow PASSED",
            "============ 9 passed in 3.1s ============",
        ],
    },
    {
        "id": "deploy-staging",
        "name": "Deploy to staging",
        "description": "Push build to the staging environment for manual QA.",
        "duration": 2.2,
        "logs": [
            "docker push registry.example.com/project:ci-build",
            "The push refers to repository [registry.example.com/project]",
            "ci-build: digest: sha256:abc123... size: 3214",
            "kubectl set image deployment/project project=registry.example.com/project:ci-build --namespace=staging",
            "deployment.apps/project image updated",
            "Waiting for rollout to finish: 1 of 2 updated replicas are available...",
            "deployment \"project\" successfully rolled out",
        ],
    },
    {
        "id": "smoke-tests",
        "name": "Smoke tests",
        "description": "Quick health checks on the staging deployment.",
        "duration": 1.5,
        "logs": [
            "curl -fsS https://staging.example.com/health",
            '{"status":"ok","database":"connected","uptime":12}',
            "curl -s -o /dev/null -w '%{http_code}' https://staging.example.com/login",
            "200",
            "curl -s -o /dev/null -w '%{http_code}' https://staging.example.com/register",
            "200",
            "All smoke tests passed ✓",
        ],
    },
    {
        "id": "deploy-production",
        "name": "Deploy to production",
        "description": "Promote the build from staging to production.",
        "duration": 2.0,
        "logs": [
            "Approval received from release manager.",
            "kubectl set image deployment/project project=registry.example.com/project:ci-build --namespace=production",
            "deployment.apps/project image updated",
            "Waiting for rollout to finish: 2 of 2 updated replicas are available...",
            "deployment \"project\" successfully rolled out",
            "Production deploy complete ✓",
        ],
    },
]


STAGE_FEEDBACK: Dict[str, Dict[str, Any]] = {
    "checkout": {
        "whatHappened": "The pipeline could not check out your code from the repository.",
        "whyItMatters": "If the runner cannot clone the repo or find the branch, no later stage can execute. This usually means the branch was deleted, the repo URL changed, or permissions are misconfigured.",
        "hints": [
            "Verify the branch name exists on the remote — did you push before opening the PR?",
            "Check repository access permissions for the CI service account.",
            "Look at the Git URL in the workflow file — does it match the actual repo?",
        ],
    },
    "install": {
        "whatHappened": "Dependency installation failed — the project could not set up its packages.",
        "whyItMatters": "Without all dependencies, nothing downstream (lint, tests, build) can run. A missing or incompatible package breaks the entire pipeline.",
        "hints": [
            "Compare your local package list with requirements.txt or package.json — is anything missing?",
            "Check if a dependency version was yanked or removed from the registry.",
            "Try running the install command locally in a clean virtual environment.",
        ],
    },
    "lint": {
        "whatHappened": "The lint or format check found code style violations.",
        "whyItMatters": "Linting enforces team-wide style consistency and catches simple bugs (unused variables, missing imports) before tests even run.",
        "hints": [
            "Run the linter locally before pushing — the same command CI uses.",
            "Look at the specific rule that fired and read its docs.",
            "Most linters have auto-fix flags (e.g. ruff --fix, black) that handle formatting automatically.",
        ],
    },
    "unit-tests": {
        "whatHappened": "One or more unit tests failed — an individual function or module behaves differently than expected.",
        "whyItMatters": "Unit tests are your first safety net. A failure here means your change broke an assumption that existing code relies on.",
        "hints": [
            "Read the first failure message — what was expected vs. what actually happened?",
            "Reproduce locally with the same test command (e.g. pytest tests/unit/ -v).",
            "Check if you changed a function signature or return value that other code depends on.",
        ],
    },
    "build": {
        "whatHappened": "The build step could not produce a deployable artifact (Docker image, binary, or package).",
        "whyItMatters": "If the artifact cannot be built, there is nothing to deploy — the pipeline stops here.",
        "hints": [
            "Look at which build step failed — is it a missing file, a syntax error, or a dependency issue?",
            "Try building locally with the same Dockerfile or build command.",
            "Check if any newly added files were committed to Git (a common oversight).",
        ],
    },
    "integration-tests": {
        "whatHappened": "Integration tests failed — multiple components did not work correctly together.",
        "whyItMatters": "Integration tests catch problems that unit tests miss: database schema mismatches, API contract changes, and configuration errors between services.",
        "hints": [
            "Check if the test database or external service is reachable in the CI environment.",
            "Look for schema changes that were applied locally but not in the CI migration.",
            "Compare environment variables between your local setup and CI config.",
        ],
    },
    "deploy-staging": {
        "whatHappened": "Deployment to the staging environment failed.",
        "whyItMatters": "Staging is your dress rehearsal — if you cannot deploy here, you would break production too. Fix staging first.",
        "hints": [
            "Check container registry credentials and network access.",
            "Look at the deployment logs — did the health check time out?",
            "Verify that environment variables and secrets are configured for the staging namespace.",
        ],
    },
    "smoke-tests": {
        "whatHappened": "Smoke tests failed — basic health checks on the deployed application returned errors.",
        "whyItMatters": "Smoke tests verify the app actually starts and critical routes respond. A failure means the deploy succeeded but the application is broken at runtime.",
        "hints": [
            "Check the application logs on the staging server — is there a startup crash?",
            "Verify environment variables (database URL, API keys) are set correctly in staging.",
            "Try hitting the health endpoint manually and read the response body.",
        ],
    },
    "deploy-production": {
        "whatHappened": "The production deployment failed after staging passed.",
        "whyItMatters": "Production serves real users. A failed deploy here may need a rollback to the previous version.",
        "hints": [
            "Compare production config with staging — is a secret missing or expired?",
            "Check if the production cluster has enough resources for the new pods.",
            "Verify the release approval step completed successfully.",
        ],
    },
}

ALL_PASS_FEEDBACK = {
    "whatHappened": "Every stage passed — your code was checked out, dependencies installed, linted, tested (unit and integration), built into an artifact, deployed to staging, smoke-tested, and promoted to production.",
    "whyItMatters": "A fully green pipeline means the automated checks agree your change is safe. This is what 'Definition of Done' looks like in CI/CD.",
    "hints": [
        "In a real project, watch production logs for the first hour after deploy.",
        "Consider adding more test coverage for edge cases you discovered.",
        "Celebrate briefly, then pick up the next task — the cycle continues!",
    ],
}


def _make_sse_event(data: dict, event: Optional[str] = None) -> str:
    """Format a dict as an SSE text frame."""
    lines: list[str] = []
    if event:
        lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data)}")
    lines.append("")
    lines.append("")
    return "\n".join(lines)


def run_pipeline_simulation(
    *,
    fail_stage: Optional[str] = None,
    speed: float = 1.0,
) -> Generator[str, None, None]:
    """Yield SSE frames simulating a CI/CD pipeline run.

    Parameters
    ----------
    fail_stage:
        If set to a stage ``id``, that stage will report a failure and the
        pipeline will stop (simulating a real red build).  *None* means all
        stages pass.
    speed:
        Multiplier applied to each stage duration.  ``0.5`` = twice as fast,
        ``2.0`` = twice as slow.  Clamped between 0.1 and 5.0.
    """
    speed = max(0.1, min(5.0, speed))
    total_stages = len(PIPELINE_STAGES)

    yield _make_sse_event(
        {
            "type": "pipeline_start",
            "totalStages": total_stages,
            "stages": [
                {"id": s["id"], "name": s["name"], "description": s["description"]}
                for s in PIPELINE_STAGES
            ],
        },
        event="pipeline",
    )

    passed = 0
    failed = False

    for idx, stage in enumerate(PIPELINE_STAGES):
        stage_id = stage["id"]

        yield _make_sse_event(
            {
                "type": "stage_start",
                "stageIndex": idx,
                "stageId": stage_id,
                "name": stage["name"],
                "description": stage["description"],
            },
            event="pipeline",
        )

        logs = stage["logs"]
        duration = stage["duration"] * speed
        per_log = duration / max(len(logs), 1)

        for log_line in logs:
            time.sleep(per_log)
            yield _make_sse_event(
                {
                    "type": "stage_log",
                    "stageIndex": idx,
                    "stageId": stage_id,
                    "log": log_line,
                },
                event="pipeline",
            )

        is_failure = fail_stage and stage_id == fail_stage
        status = "failed" if is_failure else "passed"

        if is_failure:
            yield _make_sse_event(
                {
                    "type": "stage_log",
                    "stageIndex": idx,
                    "stageId": stage_id,
                    "log": f"ERROR: {stage['name']} failed — pipeline stopped.",
                },
                event="pipeline",
            )

        yield _make_sse_event(
            {
                "type": "stage_end",
                "stageIndex": idx,
                "stageId": stage_id,
                "status": status,
            },
            event="pipeline",
        )

        if is_failure:
            failed = True
            break

        passed += 1

    result = "failed" if failed else "passed"
    feedback = (
        STAGE_FEEDBACK.get(fail_stage, {}) if failed else ALL_PASS_FEEDBACK
    )
    yield _make_sse_event(
        {
            "type": "pipeline_end",
            "result": result,
            "stagesPassed": passed,
            "totalStages": total_stages,
            "summary": (
                f"Pipeline failed at stage '{fail_stage}'."
                if failed
                else f"All {total_stages} stages passed — deploy complete."
            ),
            "feedback": feedback,
        },
        event="pipeline",
    )


def get_simulation_summary() -> Dict[str, Any]:
    """Return pipeline stage metadata (no execution)."""
    return {
        "totalStages": len(PIPELINE_STAGES),
        "stages": [
            {
                "id": s["id"],
                "name": s["name"],
                "description": s["description"],
                "estimatedDuration": s["duration"],
            }
            for s in PIPELINE_STAGES
        ],
    }
