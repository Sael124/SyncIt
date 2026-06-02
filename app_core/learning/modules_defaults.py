"""Built-in learning modules used to bootstrap dynamic module content."""

from typing import Any, Dict, List


BUILTIN_LEARNING_MODULES: List[Dict[str, Any]] = [
    {
        "moduleId": "syncit-vision",
        "title": "How teams deliver software",
        "description": "Learn the end-to-end path your code takes—from change on a branch to running software users can rely on.",
        "status": "active",
        "order": 0,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "vision-problem",
                "title": "From code change to running software",
                "content": (
                    "When you finish a programming assignment, the story is not over. On a real team, your change still "
                    "needs review, automated tests, a merge to the shared branch, and deployment to an environment "
                    "others can use. If you only practice writing code locally, the handoffs feel mysterious.\n\n"
                    "Here is the path you should be able to draw from memory:\n"
                    "1. You change code on a feature branch.\n"
                    "2. You push and open a pull request for review.\n"
                    "3. CI runs build and tests on the server.\n"
                    "4. Teammates approve; you merge to main.\n"
                    "5. The pipeline deploys to staging, then production when approved.\n"
                    "6. Someone monitors logs and user feedback; bugs become the next branch.\n\n"
                    "Each step has a purpose. Review catches logic errors tests miss. CI proves the project still builds "
                    "for everyone, not only on your laptop. Staging catches configuration mistakes before users see them.\n\n"
                    "Why courses feel hard: Git week and CI week are often separate. This learning path connects them so "
                    "you practice the full chain, not isolated tools.\n\n"
                    "Your goal: when someone asks “what happens after you push?” you can answer in order, without guessing."
                ),
                "order": 0,
            },
            {
                "sectionId": "vision-product",
                "title": "Git, CI, tests, and deployment",
                "content": (
                    "Four building blocks show up on almost every student and industry project. You should know what each "
                    "one does—not how to configure every button on day one.\n\n"
                    "Git (version control)\n"
                    "Stores history of the codebase. You branch for your task, commit snapshots, and merge through pull "
                    "requests. Git answers: who changed what, when, and can we combine two lines of work safely?\n\n"
                    "Automated tests\n"
                    "Small programs that check your code still works. Unit tests run fast on one module; integration tests "
                    "check multiple parts together. Tests answer: did this change break something we already relied on?\n\n"
                    "CI (continuous integration)\n"
                    "A service that runs build + tests every time you push. CI answers: does this change work in a clean "
                    "environment like every teammate’s machine? A green CI check means “safe to merge from a technical view.”\n\n"
                    "Deployment\n"
                    "Publishing a built version to an environment (staging or production). Deployment answers: can users "
                    "or your demo audience run the new behavior now?\n\n"
                    "They chain together: commit → push → CI → merge → deploy. Later modules go deeper on Git collaboration "
                    "and pipeline stages. For now, remember each tool’s job in that sentence."
                ),
                "order": 1,
            },
            {
                "sectionId": "vision-personas",
                "title": "Roles on a delivery team",
                "content": (
                    "On group projects you already play multiple roles. DevOps delivery is the same: different hats, "
                    "clear handoffs.\n\n"
                    "Author (you, when implementing a task)\n"
                    "• Create a branch with a clear name.\n"
                    "• Write code and tests; run tests locally before pushing.\n"
                    "• Open a pull request with description and how to test.\n"
                    "• Respond to review comments and fix CI if it fails.\n\n"
                    "Reviewer (you, when a teammate asks for review)\n"
                    "• Read the diff; run or trust CI results.\n"
                    "• Ask questions; request changes if something is unclear or risky.\n"
                    "• Approve only when you would trust the change in a shared demo.\n\n"
                    "Release / integration owner (often TA, tech lead, or rotating student)\n"
                    "• Watches main stays green.\n"
                    "• Decides when staging/production deploy happens.\n"
                    "• Coordinates rollback if a deploy breaks.\n\n"
                    "You are not “done” when code compiles on your machine. You are done when review and CI agree, and "
                    "the change is merged (and deployed if the course requires it).\n\n"
                    "Habit to build: before saying “I’m finished,” check PR status and CI—not only your IDE."
                ),
                "order": 2,
            },
        ],
    },
    {
        "moduleId": "devops-intro",
        "title": "DevOps fundamentals for students",
        "description": "Learn what DevOps means in practice, how teams deliver software, and what “done” looks like.",
        "status": "active",
        "order": 1,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "devops-overview",
                "title": "Why DevOps matters for you",
                "content": (
                    "DevOps is a way of working, not a single program you install. Development (“Dev”) and operations "
                    "(“Ops”) share responsibility for building software and running it reliably. For you as a student, "
                    "the important part is mindset: quality and speed are not opposites when the team automates checks "
                    "and learns from production feedback.\n\n"
                    "In a healthy DevOps culture you will see:\n"
                    "• Small, frequent changes instead of one huge release at the end of the semester.\n"
                    "• Automated tests that run on every change so bugs surface early.\n"
                    "• Clear ownership—if you break the build, you help fix it.\n"
                    "• Blameless learning when something fails in staging; the goal is to improve the process.\n\n"
                    "Why integrated learning helps: if you only practice Git in week 3 and CI in week 8, you may not "
                    "connect them. These modules practice the handoffs—commit, review, test, deploy—as one story.\n\n"
                    "When you interview or join a student project team, interviewers often ask: “What happens after you "
                    "push code?” DevOps fundamentals give you a clear answer."
                ),
                "order": 0,
            },
            {
                "sectionId": "devops-pipeline",
                "title": "The delivery pipeline (student view)",
                "content": (
                    "A delivery pipeline is the path your code takes from your laptop to something users can run. "
                    "You do not need to memorize every vendor tool on day one—but you should recognize the stages.\n\n"
                    "Typical student/team flow:\n"
                    "1. Plan — pick a task (user story, issue, or lab requirement).\n"
                    "2. Code — create a branch, write code, commit locally.\n"
                    "3. Share — push and open a pull request so others can review.\n"
                    "4. Verify — CI runs automated build and tests on the server.\n"
                    "5. Integrate — merge to main when review and CI pass.\n"
                    "6. Deploy — publish to a test or staging environment, then production when approved.\n"
                    "7. Observe — check logs, errors, or metrics and feed fixes back into step 1.\n\n"
                    "In SYNCIT you interact through the browser; the platform’s backend and database store your "
                    "progress and quiz results. On real projects, Git hosts your history, a CI service (such as "
                    "GitHub Actions) runs checks, and deployment tools push builds to servers or containers.\n\n"
                    "Memory hook: branch → commit → PR → CI → merge → deploy. Say it out loud once; it will help in "
                    "later modules."
                ),
                "order": 1,
            },
            {
                "sectionId": "devops-release",
                "title": "Quality gates and Definition of Done",
                "content": (
                    "Teams use quality gates to prevent broken work from moving forward. A quality gate is a rule like "
                    "“unit tests must pass” or “at least one reviewer approved the PR.” If the gate fails, the change "
                    "does not merge or deploy until someone fixes it.\n\n"
                    "Definition of Done (DoD) is your team’s checklist for “this story is truly finished.” For students, "
                    "a realistic DoD might include:\n"
                    "• Code compiles or runs without errors.\n"
                    "• Unit tests pass locally and in CI.\n"
                    "• A teammate reviewed the pull request.\n"
                    "• Documentation or README updated if behavior changed.\n"
                    "• Feature verified in staging (or a demo environment).\n\n"
                    "Why this matters to you: “I pushed my code” is not the same as “I finished the task.” Finish means "
                    "the whole pipeline agrees you are done.\n\n"
                    "In labs, rushing past review or tests often creates late-night debugging. Slowing down at the "
                    "gates saves time overall. Treat red CI the same way you would treat a failing exam review—fix the "
                    "root cause, do not hide it."
                ),
                "order": 2,
            },
        ],
    },
    {
        "moduleId": "git-collab",
        "title": "Git collaboration for students",
        "description": "Practice how student teams branch, review, and merge code safely on shared projects.",
        "status": "active",
        "order": 2,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "git-branches",
                "title": "Branching strategy",
                "content": (
                    "On student teams, Git chaos usually starts the same way: everyone commits to one branch, or "
                    "branches live for weeks and become impossible to merge. A simple strategy prevents most of that pain.\n\n"
                    "Core rules you should follow:\n"
                    "• Keep one main branch that always builds and is safe to deploy (or demo).\n"
                    "• For each task, create a short-lived feature branch from main.\n"
                    "• Name branches so teammates know what they are: feature/login-form, fix/nav-crash, docs/readme.\n"
                    "• Push your branch and open a pull request when you want feedback—not when the task is secretly half-done.\n"
                    "• Merge only after review and passing automated checks.\n\n"
                    "Why short-lived branches? The longer you wait, the more conflicts you collect and the harder it is "
                    "to integrate. Small branches mean small reviews, which instructors and teammates can actually read.\n\n"
                    "Prerequisite for this module: you should already know how to commit and push your own work locally. "
                    "This module focuses on collaboration, not your first git init.\n\n"
                    "Student habit to build: before starting homework, pull latest main, branch, then code."
                ),
                "order": 0,
            },
            {
                "sectionId": "git-pr",
                "title": "Pull requests and code review",
                "content": (
                    "A pull request (PR) is a proposal: “Please merge my branch into main.” For students, a PR is also "
                    "a learning conversation—not an exam to click Approve on.\n\n"
                    "Write a useful PR description:\n"
                    "• What changed? (one or two sentences)\n"
                    "• Why? (link the assignment, issue, or user story)\n"
                    "• How to test? (steps a reviewer can follow in two minutes)\n"
                    "• Screenshots or logs if the change is visual or tricky\n\n"
                    "As the author, you should expect comments. Reviewers might ask for clearer names, tests, or smaller "
                    "scope. That is normal professional practice, not personal criticism.\n\n"
                    "As a reviewer (when your course asks you to review peers):\n"
                    "• Read the diff, do not only skim the title.\n"
                    "• Be specific: “This function needs a null check when input is empty.”\n"
                    "• Approve only when you would trust this code in a shared demo.\n\n"
                    "A PR is done when: at least one approval (per team rules), all CI checks green, and no unresolved "
                    "required comments."
                ),
                "order": 1,
            },
            {
                "sectionId": "git-merge",
                "title": "Protected branches and safe merges",
                "content": (
                    "Protecting main means the hosting platform blocks direct pushes. Everyone must use a PR. That "
                    "sounds strict, but it is what stops “quick fixes” from breaking the project the night before demo day.\n\n"
                    "Typical protection rules you will see:\n"
                    "• Pull request required before merge.\n"
                    "• CI must pass (build + tests).\n"
                    "• At least one approval from a teammate or TA.\n"
                    "• Branch must be up to date with main (sometimes).\n\n"
                    "Merge conflicts happen when two people edit the same lines. Fix conflicts on your feature branch, "
                    "push again, and re-request review. Do not panic—conflicts are common, especially near deadlines.\n\n"
                    "After a successful merge, delete the feature branch. A tidy repo is easier for the next student "
                    "who clones the project.\n\n"
                    "If main turns red (broken build), treat it as a team emergency: pause new merges, identify the "
                    "failing commit, and fix or revert. Restoring a green main is more important than starting new features.\n\n"
                    "Your takeaway: main is shared truth; your branch is your draft until review and CI say otherwise."
                ),
                "order": 2,
            },
        ],
    },
    {
        "moduleId": "cicd-lab",
        "title": "CI/CD pipeline lab",
        "description": "Walk through build, test, staging, and release—the same stages you will see on student and industry projects.",
        "status": "active",
        "order": 3,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "cicd-build",
                "title": "Developer lane: your daily loop",
                "content": (
                    "The developer lane is where you spend most of your time: writing code on a branch and getting "
                    "fast feedback before anyone else depends on your work.\n\n"
                    "Your daily loop should look like this:\n"
                    "1. Pull latest changes from main.\n"
                    "2. Create or update your feature branch.\n"
                    "3. Write code in small commits with clear messages.\n"
                    "4. Run unit tests locally (same command CI will use, if possible).\n"
                    "5. Push and open a PR when the slice is reviewable.\n\n"
                    "Unit tests are small automated checks on one function or module. They are cheap to run and catch "
                    "regressions early. If you skip them locally, you will still see failures in CI—but fixing locally "
                    "first is faster and less embarrassing.\n\n"
                    "Fail fast is a student-friendly rule: if tests fail on your branch, fix them before asking for "
                    "review. Reviewers should not be your first test runners.\n\n"
                    "Common mistake: pushing “WIP” commits without running tests, then getting five red CI notifications. "
                    "Run tests once before every push; it becomes a habit quickly."
                ),
                "order": 0,
            },
            {
                "sectionId": "cicd-test",
                "title": "Integration and staging",
                "content": (
                    "After your PR merges to main, the integration lane takes over. This is where the team proves the "
                    "whole system still works together—not just your file in isolation.\n\n"
                    "What usually happens in integration/staging:\n"
                    "• Build an artifact (install dependencies, compile, or build a Docker image).\n"
                    "• Run integration tests that touch multiple parts (app + database, APIs, etc.).\n"
                    "• Deploy to a staging environment that looks like production but is safe to break.\n"
                    "• Run smoke tests—quick checks that the app starts and critical paths respond.\n\n"
                    "Staging is your dress rehearsal. As a student, treat a staging URL like a demo to your instructor: "
                    "if login fails there, it will fail in presentation too.\n\n"
                    "Why not deploy straight to production? Because configuration differences (environment variables, "
                    "database URLs, secrets) cause bugs that unit tests never see. Staging catches those surprises early.\n\n"
                    "When you debug staging failures, read CI logs top to bottom; the first real error is often buried "
                    "under many lines of noise."
                ),
                "order": 1,
            },
            {
                "sectionId": "cicd-release",
                "title": "Production and release discipline",
                "content": (
                    "Production is what real users (or your grading demo audience) touch. Releases should be boring: "
                    "predictable, reversible, and monitored.\n\n"
                    "Good release habits for students and juniors:\n"
                    "• Deploy only from main (or a tagged release branch), not from random feature branches.\n"
                    "• Require explicit approval for production when the course or company policy says so.\n"
                    "• Run smoke tests immediately after deploy.\n"
                    "• Know how to roll back (revert commit or redeploy previous version).\n"
                    "• Watch logs or error reporting for the first hour after go-live.\n\n"
                    "Automation tools such as GitHub Actions can run the same steps every time: checkout code, install, "
                    "test, build, deploy. That repeatability is why teams trust CI more than “it worked on my laptop.”\n\n"
                    "Humans still matter: someone should decide if today is the right day to release—especially before "
                    "exams, holidays, or demo days with no time to fix outages.\n\n"
                    "Remember: CI/CD does not remove responsibility; it makes responsibility visible earlier."
                ),
                "order": 2,
            },
        ],
    },
    {
        "moduleId": "platform-mvp",
        "title": "Environments and troubleshooting",
        "description": "Learn local vs staging vs production, repo hygiene, and how to fix a red CI build.",
        "status": "active",
        "order": 4,
        "isPublished": True,
        "sections": [
            {
                "sectionId": "mvp-auth",
                "title": "Secrets and repository hygiene",
                "content": (
                    "Student repos leak passwords and API keys every semester. Learning delivery includes learning "
                    "what must never be committed to Git.\n\n"
                    "Never commit:\n"
                    "• Passwords, API keys, tokens, private certificates.\n"
                    "• `.env` files with real credentials (use `.env.example` with fake values instead).\n"
                    "• Database dumps with real user data unless your course explicitly allows it.\n\n"
                    "Do commit:\n"
                    "• Source code, tests, Dockerfiles, CI workflow files.\n"
                    "• Example config with placeholder values and comments explaining what to set locally.\n\n"
                    "If you accidentally push a secret: rotate the key immediately, tell your team, and remove it from "
                    "history if your instructor shows you how—treat it as compromised.\n\n"
                    "Use environment variables in CI and deployment: the pipeline injects secrets at run time instead of "
                    "storing them in the repo. Locally, copy `.env.example` to `.env` and fill in your own test values.\n\n"
                    "Takeaway: Git history is public to your team forever—if it is sensitive, it does not belong in a commit."
                ),
                "order": 0,
            },
            {
                "sectionId": "mvp-learning",
                "title": "Reading CI logs and fixing red builds",
                "content": (
                    "A red CI check is normal; panicking is optional. Your job is to find the first real error and fix "
                    "the cause, not every warning below it.\n\n"
                    "Step-by-step when CI fails on your PR:\n"
                    "1. Open the failed job in GitHub Actions (or your course CI tool).\n"
                    "2. Scroll to the first red step—install, test, or lint.\n"
                    "3. Read from the first stack trace or “ERROR” line; ignore duplicate messages caused by the same root bug.\n"
                    "4. Reproduce locally if possible (`pytest`, `npm test`, same command CI uses).\n"
                    "5. Fix on your branch, commit, push—CI runs again automatically.\n\n"
                    "Common student causes:\n"
                    "• Forgot to add a new file to Git.\n"
                    "• Test passes locally but fails in CI because of missing dependency in requirements/package file.\n"
                    "• Hard-coded path that only exists on your laptop.\n"
                    "• Lint or format check you did not run before push.\n\n"
                    "Do not merge while CI is red unless your instructor explicitly allows it. Green CI is part of "
                    "Definition of Done."
                ),
                "order": 1,
            },
            {
                "sectionId": "mvp-progress",
                "title": "Local, staging, and production",
                "content": (
                    "The same codebase runs in different environments. Behavior changes because configuration changes—not "
                    "because Git “magically” breaks code.\n\n"
                    "Local (your machine)\n"
                    "Fast feedback while coding. You might use SQLite, mock services, or debug flags. “Works on my machine” "
                    "only counts after CI and staging agree.\n\n"
                    "Staging (shared pre-production)\n"
                    "Looks like production: real database type, similar URLs, feature flags. Used for demos, QA, and "
                    "integration tests. Break staging before the exam—not production.\n\n"
                    "Production (real users or final demo)\n"
                    "Stricter access, backups, monitoring. Deploys are fewer and often need approval. Rollback plan required.\n\n"
                    "Typical flow you will practice:\n"
                    "• Develop and test locally on a branch.\n"
                    "• Merge to main after PR + green CI.\n"
                    "• Pipeline deploys to staging automatically.\n"
                    "• Manual or scheduled promote to production when checks pass.\n\n"
                    "When staging fails but local works, compare environment variables, database URLs, and build commands "
                    "line by line—that is where the mismatch usually hides."
                ),
                "order": 2,
            },
        ],
    },
]
