# CodePilot AI — Engineering Readiness Audit

**Audit Date**: 2026-12-05  
**Workspace**: Project Root (`CodePilot AI`)  
**Product**: CodePilot AI — *The Intelligence Layer for Software Engineering*  
**Tagline**: Understand. Build. Test. Improve.

---

## 1. Project Overview

CodePilot AI is a full-stack developer intelligence platform built with **FastAPI** (Python 3.11+ / SQLAlchemy / Alembic / Tree-sitter / Qdrant) and **Next.js 14** (React 18 / TypeScript / Tailwind CSS / React Flow / Recharts). It delivers repository ingestion, hybrid RAG with verified file-and-line citations, interactive architecture dependency exploration, git change impact intelligence, Bug Detective, Code Review, TestForge AI 2.0 isolated test execution, a deterministic 12-category Security Auditor, Developer Onboarding Intelligence, **CodePilot Agent Mode**, and a human-approved **GitHub MCP** workflow inside a unified developer workstation.

---

## 2. Verified Platform Capabilities

| Capability | Status | Audit Evidence |
|---|---|---|
| **A. Repository Intelligence (RAG + Citations + Abstention)** | **VERIFIED** | Live ingestion of public GitHub repos `octocat/Hello-World` and `pallets/click` (`HTTP 200`); local workspace (`120` files, `823` AST chunks); grounded Q&A returned verified line-range citations (`status=verified`); unanswerable queries returned `abstention_reason=not_in_repository`, `citations=0`. |
| **B. Architecture Intelligence** | **VERIFIED** | Live architecture extraction returned `40` module nodes, `73` verified AST import edges, `1` inferred edge, `66` API endpoints, `23` SQLAlchemy DB models, `16` circular dependencies, and `22` architecture risks—rendered interactively in React Flow on `/dashboard`. |
| **C. Change Intelligence** | **VERIFIED** | Live `POST /api/v1/change-intelligence/analyze` (`HTTP 200`) parsed unified diffs, returned deterministic risk scores (`LOW`–`CRITICAL`) and `7` differential bug findings; `14/14` unit tests in `tests/test_change_intelligence.py` verified commit/branch/PR/working-tree diffs, AST symbol diffs, multi-hop impact, and base/head citations. |
| **D. Bug Detective** | **VERIFIED** | Live `POST /api/v1/bug-detective/investigate` (`HTTP 200`) returned findings explicitly separated into `confirmed` and `possible_risk`; `6/6` unit tests passed. |
| **E. Code Review** | **VERIFIED** | Live `POST /api/v1/code-review/review` on a defective diff (`eval()` + `except: pass`) returned `HTTP 200`, `verdict=changes_requested`, `score=63.0`, and `2` line-pinned findings (`app/demo.py L3 critical`, `L4 high`); `6/6` unit tests passed. |
| **F. TestForge AI 2.0** | **VERIFIED** | Live `POST /api/v1/testing/generate` created `status=pending` SHA-256 `TestApproval`; unapproved execution was strictly blocked with **`HTTP 403`**; after explicit `POST /api/v1/testing/approve`, isolated execution succeeded (`HTTP 200`, `4/4 passed`) with workspace cleanup; `21/21` TestForge & security tests passed. |
| **G. Security Auditor** | **VERIFIED** | Live `POST /api/v1/security/scan` (`HTTP 200`) scanned `120` files (triggered both via API and browser UI), reported `5` findings (`4` critical, `1` medium), redacted all detected secrets (`[REDACTED_SECRET]`), and leaked **0** raw secret tokens in JSON output. |
| **H. GitHub MCP & Human Approval** | **VERIFIED** | Live `GET /api/v1/mcp/tools` returned `15` registered MCP tools; write proposals (`create_issue`, `prepare_pull_request`) queued in pending approval state without executing externally; rejecting returned `HTTP 200` (`status=rejected`). |
| **I. CodePilot Agent Mode** | **VERIFIED** | `2/2` dedicated tests (`tests/test_agent_mode.py`) + 10-step E2E workflow (`tests/test_e2e_demo_workflow.py`) verified RAG context, plan, unified diff, 4 security gates (`HTTP 403` on unapproved/forged/tampered patch or unapproved test run), isolated workspace apply, TestForge execution, and MCP PR proposal. |
| **J. Developer Onboarding** | **VERIFIED** | `tests/test_onboarding_intelligence.py` + live browser view verified 5 guided learning paths, source-grounded setup commands, env-var names-only extraction (no secret values), and embedded Q&A. |

---

## 3. Infrastructure & UI Verification (`VERIFIED`)

- FastAPI startup & `/api/v1/health` (`200 healthy`, `11/11` engines online, SQLite connected, Alembic at head `5c901b87240b`).
- Qdrant Local Persistent Vector Store hydration & hybrid retrieval.
- Public GitHub repository ingestion (`https://github.com/octocat/Hello-World`, `https://github.com/pallets/click`) via live GitHub REST API.
- Full-stack browser UI verification across desktop (`1366×850`) and mobile (`390×844`, `0` horizontal overflow):
  - Landing Page hero (`"Your Entire Codebase. Finally Understood."`), live status badge, interactive SVG Live Intelligence Topology node interaction, and Obsidian Dark ↔ Warm Ivory Light Theme Switcher.
  - Command Center Overview with live `REPO` selector, 8 real telemetry cards, Language Distribution chart, and timestamped Intelligence Activity events.
  - `Command ⌘K` Palette, all 13 sidebar navigation routes, live React Flow Architecture Explorer, and Security Auditor UI scan with **0 browser console errors**.

---

## 4. Partial Verifications (`PARTIALLY VERIFIED`)

1. **OpenAI Live LLM Responses (`GET /api/v1/ai/test`)**: `OPENAI_API_KEY` is present in `backend/.env` and properly masked server-side (`Configured (Protected Server-Side)`). Live probe returned `HTTP 200` with `connected=False, error_type="rate_limit_error"` when the billing account had zero credits remaining (`HTTP 429`). All deterministic fallbacks executed gracefully with zero crashes.
2. **Authenticated Live GitHub Write Execution**: Read-only public GitHub ingestion and the full MCP `ApprovalManager` proposal/approve/reject gate are **VERIFIED**. When `GITHUB_TOKEN` is unset (`Public API Mode`), remote GitHub PR/Issue creation on `api.github.com` is not pushed externally.

---

## 5. Not Tested in Current Environment (`NOT VERIFIED`)

- **Docker Container Test Execution Mode**: Isolated test execution ran via the documented restricted subprocess fallback (`IsolatedTestExecutor`).
- **Remote Qdrant Cluster Mode**: Verified using Qdrant Local Persistent Storage (`QDRANT_URL` unset).
- **Automated `git push` / Live GitHub Webhook Delivery**: Intentionally disabled by design for human-in-the-loop safety.

---

## 6. Automated Test & Build Results

- **Full Backend Regression Suite** (`cd backend && python -m pytest tests/ -v`): **72 passed, 0 failed, 0 skipped** across all 12 test modules.
- **Frontend TypeScript Typecheck** (`cd frontend && npm run typecheck`): **0 errors**.
- **Frontend ESLint** (`cd frontend && npm run lint`): **0 errors** (`3` intentional `react-hooks/exhaustive-deps` warnings preserved for form controls).
- **Frontend Vitest Unit Tests** (`cd frontend && npm test`): **1 / 1 passed**.
- **Frontend Next.js Production Build** (`cd frontend && npm run build`): **VERIFIED** (all routes compiled cleanly).

---

## 7. Security Observations

| Security Domain | Status | Observation |
|---|---|---|
| **API Keys & Secrets** | **VERIFIED** | Zero hardcoded credentials across workspace source scan (`0` leaks). `/api/v1/settings` masks `OPENAI_API_KEY` and `GITHUB_TOKEN`. Security Auditor redacts every matched secret (`[REDACTED_SECRET]`). |
| **`.env` & Git Hygiene** | **PARTIALLY VERIFIED** | `.gitignore` excludes `.env`, `backend/.env`, `frontend/.env`, `*.env`, `*.db`, `qdrant_storage/`, and `isolated_workspaces/` while allowing `.env.example`. Initialize Git before pushing to a remote host and verify `git status` excludes `.env`. |
| **Path Traversal Protection** | **VERIFIED** | `GET /api/v1/repositories/1/file-content?file_path=../../backend/.env` blocked (`HTTP 404`); isolated workspace writers enforce `Path.resolve().is_relative_to(root)`. |
| **CORS Policy** | **VERIFIED** | Restricts origins to explicit `FRONTEND_URL` + localhost regex (`^https?://(localhost|127\.0\.0\.1)(:\d+)?$`) without wildcard credentials. |
| **TestForge & Agent Mode Approval Gates** | **VERIFIED** | Backend-persisted SHA-256 `TestApproval` and `AgentPatchApproval` records block unapproved, forged, rejected, or tampered executions with `HTTP 403`. |
| **MCP Write Approval Enforcement** | **VERIFIED** | All external GitHub write actions (`create_issue`, `prepare_pull_request`, `propose_doc_update`, `propose_regression_pr`) require explicit human approval in `ApprovalManager`. |
| **Multi-Tenant Authentication** | **NOT VERIFIED** | Designed as a local/single-workspace developer workstation; multi-tenant RBAC/SSO middleware is on the future roadmap. |

---

## 8. Known Limitations

1. **Restricted Subprocess Sandbox vs. Container Isolation**: When Docker is not active, TestForge AI and CodePilot Agent Mode execute approved test suites inside a restricted temporary subprocess workspace with stripped environment variables (no `OPENAI_API_KEY` or `GITHUB_TOKEN`), path-traversal validation, 64 KB stdout/stderr truncation, and process timeouts. This is not equivalent to kernel-level container isolation (Docker/gVisor/Firecracker).
2. **OpenAI Billing Quota**: Live OpenAI LLM synthesis requires active billing credits on the configured API key; otherwise CodePilot AI gracefully uses deterministic local AST/RAG/patch fallbacks.
3. **Offline CVE Dependency Table**: Security Auditor checks pinned versions against a curated offline advisory catalog rather than live NVD/OSV polling.

---

## 9. Exact Commands to Start the Application

```powershell
# Terminal 1 — Start FastAPI Backend (port 8000)
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Start Next.js Frontend (port 3000)
cd frontend
npm run dev
```

Open **`http://localhost:3000`** (Landing Page), **`http://localhost:3000/dashboard`** (Command Center), and **`http://127.0.0.1:8000/docs`** (OpenAPI docs).
