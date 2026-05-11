"""Built-in learning modules used to bootstrap dynamic module content."""

from typing import Any, Dict, List


BUILTIN_LEARNING_MODULES: List[Dict[str, Any]] = [
    {
        "moduleId": "devops-intro",
        "title": "DevOps fundamentals",
        "description": "Pipelines, environments, and delivery basics.",
        "status": "active",
        "order": 0,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "devops-overview",
                "title": "Overview",
                "content": "Understand DevOps goals, shared ownership, and rapid feedback loops.",
                "order": 0,
            },
            {
                "sectionId": "devops-pipeline",
                "title": "Pipeline flow",
                "content": "Follow source, build, test, and deploy stages as one continuous workflow.",
                "order": 1,
            },
            {
                "sectionId": "devops-release",
                "title": "Release readiness",
                "content": "Review quality gates and release criteria before production delivery.",
                "order": 2,
            },
        ],
    },
    {
        "moduleId": "git-collab",
        "title": "Git collaboration",
        "description": "Branches, reviews, and team workflows.",
        "status": "soon",
        "order": 1,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "git-branches",
                "title": "Branch strategy",
                "content": "Use short-lived branches and meaningful naming conventions.",
                "order": 0,
            },
            {
                "sectionId": "git-pr",
                "title": "Pull request flow",
                "content": "Open PRs with clear descriptions and focused review scope.",
                "order": 1,
            },
            {
                "sectionId": "git-merge",
                "title": "Merge policies",
                "content": "Apply checks and review approvals before merge to protected branches.",
                "order": 2,
            },
        ],
    },
    {
        "moduleId": "cicd-lab",
        "title": "CI/CD lab",
        "description": "Build, test, and deploy automation.",
        "status": "soon",
        "order": 2,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "cicd-build",
                "title": "Build stage",
                "content": "Prepare dependencies and compile artifacts in a repeatable way.",
                "order": 0,
            },
            {
                "sectionId": "cicd-test",
                "title": "Test stage",
                "content": "Run automated tests and quality checks before packaging.",
                "order": 1,
            },
            {
                "sectionId": "cicd-release",
                "title": "Deployment stage",
                "content": "Promote validated artifacts to target environments safely.",
                "order": 2,
            },
        ],
    },
]

