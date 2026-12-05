# CodePilot AI — Product Status

**Date**: 2026-12-05  
**Workspace**: Project Root (`CodePilot AI`)  
**Product**: CodePilot AI — *The Intelligence Layer for Software Engineering*  
**Tagline**: Understand. Build. Test. Improve.  
**Overall Readiness**: **VERIFIED — PRODUCTION WORKSTATION READY**

---

## 1. Verified Features (`VERIFIED`)

| Feature / Workflow | Verification Method & Observed Result |
|---|---|
| **Public GitHub Repository Ingestion** | Live `POST /api/v1/repositories/analyze` ingested `https://github.com/pallets/click` (`HTTP 200`, `35` files, `267` AST chunks, commit SHA `08b803cf`) and `https://github.com/octocat/Hello-World` (`HTTP 200`). |
| **Hybrid RAG + Exact Citations + Abstention** | Live `POST /api/v1/chat/ask` on `pallets/click` returned `HTTP 200`, `status=verified`, `confidence=0.77`, and `6` verified line-range citations (`docs/quickstart.md L39-L72`, `docs/faqs.md L229-L274`, `docs/complex.md L115-L142`). Unanswerable Stripe crypto query abstained honestly (`abstention_reason=not_in_repository`, `0` citations). |
| **Architecture Intelligence & React Flow Explorer** | Live `GET /api/v1/architecture/4` (`pallets/click`: `35` nodes, `6` classes) and local workspace architecture (`40` nodes, `73` verified edges, `1` inferred edge, `66` API endpoints, `23` DB tables, `16` cycles, `22` risks), rendered interactively in React Flow. |
| **Change Intelligence** | Live `POST /api/v1/change-intelligence/analyze` (`HTTP 200`, deterministic 100-pt risk score & `7` differential bug alerts) + `14/14` passing unit tests. |
| **Bug Detective** | Live `POST /api/v1/bug-detective/investigate` on `pallets/click` (`6` findings) and the local CodePilot AI workspace (`25` findings explicitly separated into `confirmed` and `possible_risk`) + `6/6` passing tests. |
| **Code Review Agent** | Live `POST /api/v1/code-review/review` on defective diff returned `verdict=changes_requested`, `score=63.0`, line-pinned `critical` (`eval`) and `high` (`except: pass`) comments + `6/6` passing tests. |
| **TestForge AI 2.0 (Approval Gate + Isolated Run)** | Live on `pallets/click` (`docs/conf.py`): `POST /testing/generate` created `status=pending`; unapproved `POST /testing/execute` was blocked with **`HTTP 403`**; after `POST /testing/approve`, isolated execution returned **`HTTP 200`, `4/4 passed`** with automatic workspace cleanup. `21/21` TestForge & security tests passed. |
| **AI Security Auditor** | Live `POST /api/v1/security/scan` (`120` files, `HTTP 200`) detected `5` findings with strict `[REDACTED_SECRET]` masking and **0 raw secret leaks** in JSON output or source files. |
| **Developer Onboarding Intelligence** | Verified 5 guided learning paths, source-grounded install/test/deploy extraction, env-var names-only (zero secret values), and embedded Q&A. |
| **CodePilot Agent Mode** | Verified full end-to-end pipeline (RAG context → plan → unified diff → pre-flight checks → SHA-256 patch approval → isolated apply → TestForge regression run → MCP PR proposal) + `HTTP 403` on tampered/unapproved patches. |
| **MCP Human Approval & Zero Unauthorized Writes** | Live `GET /api/v1/mcp/tools` (`15` tools); `prepare_pull_request` on `pallets/click` queued in pending status without touching GitHub; rejecting returned `HTTP 200` (`approval_status=rejected`, `executed=False`). |
| **Frontend-to-Backend Connectivity & UI** | Live browser verified dashboard connected to backend API: rendered all 8 telemetry cards and real Intelligence Activity events with **0 browser console errors**. Desktop (`1366×850`) and mobile (`390×844`, `0` horizontal overflow) layouts, Dark/Light themes, and `Command ⌘K` palette verified. |
| **Build, Typecheck, Lint & Automated Tests** | Frontend: `npm run typecheck` (**0 errors**), `npm run lint` (**0 errors**, `3` intentional form-state warnings), `npm test` (**1/1 passed**), `npm run build` (**5/5 routes compiled**). Backend: **72/72 tests passed** across all 12 test modules. |

---

## 2. Partial Verifications (`PARTIALLY VERIFIED`)

1. **OpenAI Live LLM Responses (`GET /api/v1/ai/test`)**: `OPENAI_API_KEY` is configured in `backend/.env` and masked server-side (`Configured (Protected Server-Side)`), while the account returned `rate_limit_error` (`HTTP 429` — zero billing credits remaining). Deterministic local fallbacks (local code embeddings, AST synthesis, deterministic risk/review/patch engines) handled `429` cleanly without failing any workflow.
2. **Remote GitHub Write Execution**: `GITHUB_TOKEN` is unset (`Public API Mode`), so public GitHub ingestion and the local MCP human-approval queue (`pending` → `rejected`) are verified while actual remote GitHub PR/Issue creation on `api.github.com` was not pushed externally.
3. **Git Repository Initialization**: `.gitignore` excludes `.env`, `backend/.env`, `frontend/.env`, `*.env`, `*.db`, `qdrant_storage/`, and `isolated_workspaces/`, and static source scanning confirmed **0 secret leaks**. Note that the project root does not yet have a `.git` folder initialized; initialize Git and confirm `git status` excludes `.env` and `*.db` before pushing to a remote host.

---

## 3. Known Limitations

- **Restricted Subprocess Execution (Not Container Isolation)**: When Docker is unavailable, TestForge AI and CodePilot Agent Mode execute approved Python tests in a restricted temporary subprocess workspace with stripped environment variables (no host secrets), path-traversal guards, 64 KB output caps, and strict timeouts. This is **not** equivalent to kernel-level container isolation (Docker/gVisor).
- **Local Port Availability**: If ports `8000` or `3000` are occupied by other local services, start CodePilot AI on alternate ports (for example `8010` and `3010`) as shown below.
- **3 Remaining ESLint `react-hooks/exhaustive-deps` Warnings**: Intentionally preserved in `ChangeIntelligenceView.tsx`, `DeveloperOnboardingView.tsx`, and `McpActionsView.tsx` so changing form dropdowns does not trigger unintended automatic re-fetches.
- **Offline Dependency CVE Table**: Security Auditor checks pinned dependencies against a curated offline advisory list rather than live NVD/OSV API queries.

---

## 4. Startup Instructions

### Standard Ports (`8000` & `3000`)
```powershell
# Terminal 1 — Backend (FastAPI)
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Frontend (Next.js)
cd frontend
npm run dev
```

- **Landing Page**: `http://localhost:3000`
- **Command Center**: `http://localhost:3000/dashboard`
- **Backend Health**: `http://127.0.0.1:8000/api/v1/health`
- **OpenAPI Docs**: `http://127.0.0.1:8000/docs`

### Alternate Ports (`8010` & `3010`)
```powershell
# Terminal 1 — Backend
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010

# Terminal 2 — Frontend
cd frontend
$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8010'; npx next dev -p 3010
```
