"""CI/CD pipeline simulation service — five-stage pipeline with SSE streaming."""

from __future__ import annotations

import json
import time
from typing import Any, Dict, Generator, List, Optional

from app_core.learning.cicd_simulation_defaults import PIPELINE_STAGE_ORDER

PIPELINE_STAGES: List[Dict[str, Any]] = [
    {
        "id": "setup",
        "name": "Setup",
        "description": "Clone repository and install dependencies on the CI runner.",
        "duration": 3.2,
        "logs": [
            "git clone https://github.com/team/project.git",
            "Cloning into 'project'...",
            "Receiving objects: 100% (1842/1842), done.",
            "git checkout feature/login-page",
            "Switched to branch 'feature/login-page'",
            "pip install -r requirements.txt",
            "Collecting flask==3.1.1",
            "Collecting pytest==8.3.5",
            "Successfully installed 42 packages",
        ],
    },
    {
        "id": "build",
        "name": "Build",
        "description": "Compile the project and run lint or format gates.",
        "duration": 2.0,
        "logs": [
            "ruff check . --select E,W,F",
            "All checks passed!",
            "black --check .",
            "All done! ✓ 38 files would be left unchanged.",
            "python -m compileall -q app/ tests/",
            "Compile check passed.",
        ],
    },
    {
        "id": "test",
        "name": "Test",
        "description": "Run unit and integration automated tests.",
        "duration": 5.5,
        "logs": [
            "── Unit tests ──",
            "pytest tests/unit/ -v --tb=short",
            "tests/unit/test_auth.py::test_login_valid PASSED",
            "tests/unit/test_api.py::test_health_endpoint PASSED",
            "============ 18 passed in 2.4s ============",
            "── Integration tests ──",
            "pytest tests/integration/ -v --tb=short",
            "tests/integration/test_rbac.py::test_admin_access PASSED",
            "tests/integration/test_auth_session.py::test_full_login_flow PASSED",
            "============ 9 passed in 3.1s ============",
        ],
    },
    {
        "id": "package",
        "name": "Package",
        "description": "Build and publish a deployable artifact.",
        "duration": 2.8,
        "logs": [
            "docker build -t project:release .",
            "Step 1/6 : FROM python:3.12-slim",
            "Step 2/6 : WORKDIR /app",
            "Step 3/6 : COPY requirements.txt .",
            "Step 4/6 : RUN pip install -r requirements.txt",
            "Step 5/6 : COPY . .",
            "Step 6/6 : CMD [\"gunicorn\", \"main:app\"]",
            "Successfully built a1b2c3d4e5f6",
            "docker push registry.example.com/project:release",
            "release: digest: sha256:abc123... size: 3214",
        ],
    },
    {
        "id": "deploy",
        "name": "Deploy",
        "description": "Deploy to staging, run smoke tests, then promote to production.",
        "duration": 6.0,
        "logs": [
            "── Staging ──",
            "kubectl set image deployment/project project=registry.example.com/project:release --namespace=staging",
            "deployment.apps/project successfully rolled out",
            "── Smoke tests ──",
            "curl -fsS https://staging.example.com/health",
            '{"status":"ok","database":"connected"}',
            "curl -s -o /dev/null -w '%{http_code}' https://staging.example.com/login",
            "200",
            "All smoke tests passed ✓",
            "── Production ──",
            "Approval received from release manager.",
            "kubectl set image deployment/project project=registry.example.com/project:release --namespace=production",
            "deployment \"project\" successfully rolled out",
            "Production deploy complete ✓",
        ],
    },
]

STAGE_FEEDBACK: Dict[str, Dict[str, Any]] = {
    "setup": {
        "whatHappened": "The pipeline could not prepare the CI runner — checkout or dependency install failed.",
        "whyItMatters": "Without code and packages on the runner, no later stage can execute.",
        "hints": [
            "Verify the branch exists on the remote and was pushed before CI ran.",
            "Compare requirements with what installs locally in a clean environment.",
            "Check repository access permissions for the CI service account.",
        ],
    },
    "build": {
        "whatHappened": "The Build stage failed — compile or quality gates did not pass.",
        "whyItMatters": "Fix build and lint issues before running heavier tests or creating artifacts.",
        "hints": [
            "Run the same lint and compile commands locally before pushing.",
            "Read the first error in the log — later lines are often cascading failures.",
            "Ensure all new files were committed to Git.",
        ],
    },
    "test": {
        "whatHappened": "Automated tests failed — unit and/or integration checks did not pass.",
        "whyItMatters": "Tests protect the team from shipping regressions. A red Test stage should block deploy.",
        "hints": [
            "Reproduce locally with the same pytest command shown in the log.",
            "For integration failures, check database connectivity and environment variables.",
            "Fix the first failing test before investigating the rest.",
        ],
    },
    "package": {
        "whatHappened": "Packaging failed — no deployable artifact was produced.",
        "whyItMatters": "Deploy promotes a verified artifact. Without Package, there is nothing safe to release.",
        "hints": [
            "Try building the Docker image or bundle locally with the same command.",
            "Check for missing files referenced in the Dockerfile or build script.",
            "Ensure earlier stages passed — Package usually runs only on green pipelines.",
        ],
    },
    "deploy": {
        "whatHappened": "Deployment failed — staging, smoke tests, or production promotion did not succeed.",
        "whyItMatters": "Users depend on healthy rollouts. Failed smoke tests mean the app may be broken at runtime.",
        "hints": [
            "Read smoke test output — health endpoints often reveal config or startup crashes.",
            "Compare staging secrets and environment variables with a known-good environment.",
            "Do not promote to production when staging or smoke checks fail.",
        ],
    },
}

ALL_PASS_FEEDBACK = {
    "whatHappened": (
        "All five stages passed — setup, build, test, package, and deploy completed successfully."
    ),
    "whyItMatters": (
        "A fully green pipeline means automated gates agree your change is safe to ship."
    ),
    "hints": [
        "Try injecting a failure at different stages to see how the pipeline stops.",
        "Watch which log lines appear in each stage on your next run.",
        "Compare this flow with CI/CD documentation for your next team project.",
    ],
}


def _make_sse_event(data: dict, event: Optional[str] = None) -> str:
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
    """Yield SSE frames simulating a five-stage CI/CD pipeline run."""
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
    feedback = STAGE_FEEDBACK.get(fail_stage, {}) if failed else ALL_PASS_FEEDBACK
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
        "stageOrder": list(PIPELINE_STAGE_ORDER),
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
