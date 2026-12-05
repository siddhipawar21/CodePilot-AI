# CodePilot AI — Security Architecture & Limitations

## 1. Core Security Guardrails

1. **Zero Hardcoded Credentials & Automatic Secret Redaction**
   - All API keys (`OPENAI_API_KEY`, `GITHUB_TOKEN`) live strictly in `backend/.env` and are never exposed to the browser or committed to git.
   - `app/core/security.py` (`redact_secrets`, `mask_secret`) redacts OpenAI keys (`sk-...`), GitHub tokens (`ghp_...`, `github_pat_...`), AWS access keys (`AKIA...`), and private key blocks from logs, exceptions, and UI payloads.
   - **AI Security Auditor** redacts every matched secret literal (`[REDACTED_SECRET]`) before persisting findings or returning JSON.
   - **Developer Onboarding** extracts environment variable **names** only — never values.

2. **Cryptographic Human-in-the-Loop Approvals (SHA-256 Bound)**
   - **TestForge AI (`TestApproval`)**: Generated test execution requires a backend-persisted `approval_token` whose status is `approved` and whose SHA-256 `content_hash` matches the submitted test code. Unapproved, rejected, forged, or post-approval-modified tests are blocked with **HTTP 403**.
   - **CodePilot Agent Mode (`AgentPatchApproval`)**: Multi-file patches are bound via SHA-256 (`compute_patch_hash`). Applying an unapproved/rejected/forged/tampered patch or preparing a PR prior to approval is strictly blocked with **HTTP 403**.
   - **MCP Write Actions (`ApprovalManager`)**: External GitHub writes (`create_issue`, `prepare_pull_request`, `propose_doc_update`, `propose_regression_pr`) always enter `pending_approval` and never execute automatically without an explicit human decision.

3. **Zero Autonomous Production Mutation**
   - CodePilot AI **never** automatically pushes commits, merges pull requests, deletes repository files, or overwrites production files on disk.
   - Approved Agent Mode patches are applied **exclusively inside an isolated temporary workspace** (`isolated_workspaces/agent_task_<id>/`) that is cleaned up after verification.

4. **Path Traversal, Input Validation & Rate Limiting**
   - Repository file inspection, isolated workspace writers, and git diff operations enforce strict relative-path validation (`Path.resolve().is_relative_to(root)`), rejecting `../` and absolute escapes.
   - FastAPI endpoints validate payloads via Pydantic v2 schemas and enforce per-IP rate limiting via `RateLimitMiddleware`.
   - Repository indexing excludes `.env`, `*.pem`, `*.key`, `id_rsa`, and binary files.

## 2. Documented Sandbox & Operational Limitations

We explicitly document current boundaries rather than over-claiming production-grade container isolation:

- **Subprocess Sandbox Fallback**: When Docker is unavailable on the host machine, TestForge AI and CodePilot Agent Mode execute approved Python tests in a **restricted temporary subprocess workspace** with stripped environment variables (no `OPENAI_API_KEY` or `GITHUB_TOKEN`), strict execution timeout (`TEST_EXECUTION_TIMEOUT_SECONDS`), 64 KB stdout/stderr truncation, and post-run directory cleanup. Because it shares the host OS kernel without Docker/seccomp/gVisor isolation, untrusted malicious code should only be executed after human code inspection or inside a dedicated Docker container.
- **Static Dependency Advisories**: Phase 7 dependency CVE scanning uses a deterministic curated advisory table for offline reliability rather than live NVD/OSV API polling.
- **OpenAI Quota Resilience**: If `OPENAI_API_KEY` is missing or hits HTTP 429 quota limits, CodePilot AI automatically falls back to local deterministic embeddings, verified AST extraction, and deterministic patch/report engines without failing silently or hallucinating citations.
