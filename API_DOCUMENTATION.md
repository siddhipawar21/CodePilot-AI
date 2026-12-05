# CodePilot AI — REST API Documentation

Base URL: `http://127.0.0.1:8000/api/v1` (Interactive OpenAPI docs at `http://127.0.0.1:8000/docs`)

## System & Health
- `GET /health` — Health check reporting database, OpenAI config, indexed repository count, and online status of all 11 engines.
- `GET /settings` — Masked runtime configuration and active security policy list.
- `POST /ai/test-openai` — Live probe against the OpenAI Responses API (`client.responses.create`).

## Repositories & Synchronization
- `GET /repositories/overview` — Workspace KPIs and connected repositories.
- `GET /repositories` — List all indexed repositories.
- `GET /repositories/{repo_id}` — Detailed repository metadata, folder tree, languages, frameworks, and important files.
- `POST /repositories/analyze` — Connect & ingest a GitHub (`https://github.com/owner/repo`) or local (`local:///path`) repository.
- `GET /repositories/{repo_id}/file?file_path=...&start_line=...&end_line=...` — Inspect verified file content (path-traversal protected).
- `POST /sync/{repo_id}` — Synchronize repository changes incrementally.

## Repository Intelligence (Hybrid RAG Chat)
- `POST /chat/ask` — Ask a repository question; returns grounded answer, verified file:line citations, confidence score, and multi-agent trace.
- `GET /chat/conversations/{repo_id}` — List chat history for a repository.

## Phase 6 — Architecture Intelligence
- `GET /architecture/{repo_id}` — Returns React Flow module graph (verified vs inferred edges), cross-file function call graph, class inheritance hierarchy, API endpoint map, frontend↔backend connection map, SQLAlchemy DB relationship map, DFS circular dependencies, architecture risks, and entry points.
- `POST /architecture/{repo_id}/ask` — Natural-language architecture Q&A grounded in RAG + verified architectural snapshot (`{ "question": "..." }`).

## Phase 5 — Repository Change Intelligence
- `POST /change-intelligence/analyze` — Analyze changes (`latest_commit`, `commit_compare`, `branch_compare`, `pull_request`, `local_uncommitted`).
- `GET /change-intelligence/{repo_id}/latest` — Latest persisted change analysis record.
- `GET /change-intelligence/{repo_id}/history` — Historical change intelligence audit log.
- `GET /change-intelligence/record/{record_id}` — Retrieve specific analysis record.
- `POST /change-intelligence/{repo_id}/propose-doc-update` — Queue human-approved documentation patch proposal.
- `POST /change-intelligence/{repo_id}/propose-regression-pr` — Queue human-approved regression test PR proposal.

## Phase 2 & 3 — Bug Detective & Code Review
- `POST /bug-detective/investigate` — Modes: `repo`, `files`, `function`, `stack_trace`, `user_description`.
- `POST /code-review/review` — Modes: `file`, `files`, `diff`, `pr`.
- `POST /code-review/generate-pr` — Queue human-approved code review PR proposal.
- `GET /code-review/{repo_id}/history` — Code review history.

## Phase 4 — TestForge AI 2.0
- `GET /testing/{repo_id}/coverage` — Repository coverage analysis & missing test identification.
- `POST /testing/generate` — Generate context-aware test suite + cryptographic `approval_token` (`status: pending`).
- `POST /testing/approve` & `POST /testing/reject` — Approve or reject generated test suite (`approval_token`).
- `POST /testing/execute` — Execute approved test suite in isolated workspace (HTTP 403 if unapproved/forged/tampered).
- `GET /testing/{repo_id}/history` — Execution history and 8-way failure diagnosis.

## Phase 7 — AI Security Auditor
- `POST /security/scan` — Run deterministic 12-category security audit (`{ "repository_id": 1 }`); returns redacted findings, CWE, severity counts, and security score.
- `GET /security/{repo_id}/latest` — Latest persisted security audit record.
- `GET /security/{repo_id}/history` — Security audit history.

## Phase 8 — Developer Onboarding Intelligence
- `POST /onboarding/generate` — Generate personalized onboarding guide (`learning_path`: `Beginner Developer` | `Frontend Developer` | `Backend Developer` | `AI/ML Developer` | `Full-Stack Developer`).
- `GET /onboarding/{repo_id}` — Retrieve saved onboarding guides.
- `POST /onboarding/{repo_id}/ask` — Ask questions while reading the onboarding guide.

## Phase 9 — CodePilot Agent Mode
- `POST /agent/tasks` — Launch agent task (RAG context → architecture → plan & risks → multi-file diff → pre-flight checks → SHA-256 `AgentPatchApproval`).
- `GET /agent/tasks/{repo_id}` — List agent tasks for a repository.
- `GET /agent/task/{task_id}` — Inspect full agent task state, diff, approvals, and test results.
- `POST /agent/task/{task_id}/review-patch` — Explicitly approve or reject the SHA-256 bound patch.
- `POST /agent/task/{task_id}/apply-and-generate-tests` — Apply approved patch in isolated workspace and generate TestForge regression suite (HTTP 403 if unapproved/tampered).
- `POST /agent/task/{task_id}/approve-tests` — Explicitly approve or reject generated regression tests.
- `POST /agent/task/{task_id}/execute-tests` — Execute approved regression tests in isolated workspace & diagnose failures (HTTP 403 if unapproved).
- `POST /agent/task/{task_id}/prepare-pr` — Queue human-approved MCP Pull Request proposal.

## GitHub MCP Actions
- `GET /mcp/tools` — List MCP read & write tools.
- `POST /mcp/invoke` — Invoke an MCP tool (read executes immediately; writes create pending approval).
- `GET /mcp/{repo_id}/approvals` — List pending/reviewed MCP approval requests.
- `POST /mcp/approvals/{approval_id}/decision` — Approve or reject a queued MCP write action.
- `GET /mcp/{repo_id}/logs` — List MCP action execution logs.
