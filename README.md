# CodePilot AI
### The Intelligence Layer for Software Engineering
**Understand. Build. Test. Improve.**

An intelligent engineering platform for understanding codebases, analyzing software architecture, detecting bugs, generating tests, and assisting controlled software development workflows.

---

## 1. Product Introduction

**CodePilot AI** is an independent, source-grounded software engineering workstation built for developers and engineering teams working across complex multi-language repositories. By combining hybrid code retrieval (Qdrant + BM25), Tree-sitter AST intelligence, deterministic security and risk analysis, isolated regression test execution, and a human-approved Model Context Protocol (MCP) workflow, CodePilot AI turns repository understanding, verification, and controlled change authoring into one cohesive workflow:

**UNDERSTAND → ANALYZE → DETECT → REVIEW → BUILD → TEST → IMPROVE**

---

## 2. Problem Being Solved

Modern engineering teams spend significant time onboarding onto unfamiliar codebases, tracing cross-file execution paths, evaluating risky pull requests, diagnosing defects, writing regression tests, and auditing security regressions. Conventional AI coding assistants lack persistent multi-language AST awareness, frequently hallucinate file and line citations, cannot validate generated patches against isolated test runs, and introduce operational risk when granted unguarded write access to repositories.

CodePilot AI addresses these gaps by grounding answers in verified source line ranges, explicitly distinguishing confirmed static relationships from inferred flows, binding patch and test execution to cryptographic SHA-256 approvals, and keeping external repository write actions strictly human-gated.

---

## 3. Key Capabilities

- **Source-Grounded Code Intelligence**: Ingests GitHub or local repositories, parses 10 programming languages with Tree-sitter, indexes AST-aware chunks in Qdrant, and verifies every citation against actual source files with honest abstention when evidence is missing.
- **Interactive Architecture Exploration**: Builds module dependency graphs (confirmed imports vs. inferred flows), function call graphs, class inheritance hierarchies, API endpoint maps, frontend-to-backend route connections, database ForeignKey schemas, and circular dependency alerts.
- **Deterministic Risk & Security Analysis**: Scores git changes on an explainable 100-point risk model and audits codebases across 12 deterministic security categories with strict credential redaction.
- **Isolated Verification & Controlled Workflows**: Generates context-aware tests, runs approved test suites inside restricted temporary workspaces, and orchestrates plan-to-patch engineering tasks in **CodePilot Agent Mode** with human-approved **GitHub MCP** proposals.

---

## 4. Technical Architecture

```mermaid
flowchart TB
    UI["Next.js 14 Developer Workspace\n(React Flow, Diff Viewer, 13 Cohesive Views)"] -->|REST /api/v1| API["FastAPI Backend\n(Validation, CORS, Secret Redaction)"]

    subgraph Intelligence["Code & Architecture Intelligence"]
        RAG["Hybrid RAG + Multi-Hop Flow\n(Qdrant + BM25 + Citation Verifier)"]
        TS["Tree-sitter Multi-Language AST\n& Cross-File Symbol Resolver"]
        ARCH["Architecture Intelligence\n(Graphs, APIs, DB, Cycles)"]
        CI["Change Intelligence\n(Git Diff, AST Diff, 100-pt Risk)"]
        ONB["Developer Onboarding\n(5 Learning Paths, Grounded Setup)"]
    end

    subgraph Quality["Quality, Security & Testing"]
        BUG["Bug Detective"]
        REV["Code Review Agent"]
        SEC["AI Security Auditor\n(12 Deterministic Rules)"]
        TF["TestForge AI 2.0\n(Isolated Runner + SHA-256 Approval)"]
    end

    subgraph Agent["Controlled Agent & MCP Layer"]
        AGM["CodePilot Agent Mode\n(Plan -> Diff -> Approve -> Sandbox -> Test -> PR)"]
        MCP["MCP Server & ApprovalManager\n(Human-Gated GitHub Writes)"]
    end

    API --> Intelligence
    API --> Quality
    API --> Agent
    AGM --> RAG & ARCH & SEC & TF & MCP
    Intelligence & Quality & Agent --> DB[("SQLite + Alembic Migrations")]
    RAG --> QDRANT[("Qdrant Vector Store")]
    API -.->|Optional Responses API| OAI["OpenAI Responses API"]
```

For deeper subsystem design details, see [ARCHITECTURE.md](./ARCHITECTURE.md).

---

## 5. Technology Stack

- **Frontend**: Next.js 14 (App Router), React 18, TypeScript 5.6, Tailwind CSS, `@xyflow/react` (React Flow), Recharts, Lucide Icons, Vitest.
- **Backend**: FastAPI, Python 3.11+, SQLAlchemy 2.0, Alembic, Pydantic v2, Tree-sitter (10 languages), Pytest.
- **Retrieval & AI**: Qdrant Vector Store (local persistent storage or remote cluster), BM25 lexical fusion, local code embeddings, and optional OpenAI Responses API (`openai` Python SDK) with deterministic local fallbacks.
- **Integrations**: Model Context Protocol (MCP) server (`backend/app/mcp/server.py`), GitHub REST API client, and Git CLI diff engine.

---

## 6. Features

See [FEATURES.md](./FEATURES.md) for full module capabilities and [PRODUCT_DEMO_GUIDE.md](./PRODUCT_DEMO_GUIDE.md) for a guided product walkthrough.

1. **Repository Intelligence (Hybrid RAG + Citation Verifier)**: Multi-language Tree-sitter ingestion, semantic + lexical retrieval, multi-hop call chain expansion, exact file/line verification, and zero-hallucination abstention.
2. **Architecture Intelligence Explorer**: Interactive React Flow dependency map, call graph, class inheritance graph, API route catalog, frontend-to-backend route verifier, SQLAlchemy table relationships, circular dependency detection, and Architecture Q&A.
3. **Repository Change Intelligence**: Commit, branch, pull request, and working-tree diff analysis with AST symbol diffs, direct/indirect blast radius, explainable 100-point risk scoring, differential bug detection, TestForge target selection, and documentation drift checks.
4. **Bug Detective**: Repository-wide scanning, targeted file/function analysis, stack-trace root-cause investigation, and issue diagnosis with strict `confirmed` vs. `possible_risk` separation.
5. **Intelligent Code Review**: Single-file, multi-file, git diff, and PR reviews generating quality scores, line-pinned actionable feedback, and human-gated PR proposals.
6. **TestForge AI 2.0**: Coverage gap detection, context-aware unit/integration/regression test generation, SHA-256 bound human approval, isolated subprocess execution with stripped environment and timeouts, 8-way failure diagnosis, and test quality auditing.
7. **AI Security Auditor**: Deterministic 12-category scanner covering hardcoded secrets (redacted as `[REDACTED_SECRET]`), authentication/authorization flaws, SQLi, XSS, unsafe deserialization, path traversal, command injection, insecure file handling, weak cryptography, dangerous configuration, and pinned dependency advisories.
8. **Developer Onboarding Intelligence**: Source-grounded onboarding guides across 5 learning paths (`Beginner`, `Frontend`, `Backend`, `AI/ML`, `Full-Stack`) with environment variable names only (zero secret leakage) and embedded codebase Q&A.
9. **CodePilot Agent Mode**: End-to-end engineering workflow covering context retrieval, architecture inspection, implementation planning, multi-file unified diffs, pre-flight security/bug/review checks, SHA-256 patch approval, isolated workspace patching, TestForge regression testing, and human-gated MCP PR preparation.
10. **GitHub MCP Server & Approval Queue**: Read-only GitHub inspection tools paired with human-approved write action proposals (`create_issue`, `prepare_pull_request`, `propose_doc_update`, `propose_regression_pr`).

---

## 7. Installation Instructions

See [SETUP.md](./SETUP.md) for full environment setup and troubleshooting details.

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- Git

### Setup Steps
```bash
# 1. Clone the repository
git clone https://github.com/codepilot-ai/codepilot-ai.git
cd codepilot-ai

# 2. Copy the environment template (never commit .env files)
cp .env.example backend/.env

# 3. Install backend dependencies and run database migrations
cd backend
pip install -r requirements.txt
python -m alembic upgrade head

# 4. Install frontend dependencies
cd ../frontend
npm install
```

---

## 8. Environment Configuration

Configure runtime settings inside `backend/.env` (modeled on `.env.example`):

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Optional | SQLAlchemy connection string (defaults to `sqlite:///./codepilot.db`) |
| `OPENAI_API_KEY` | Optional | Enables OpenAI Responses API synthesis; safe deterministic fallbacks remain active when unset or rate-limited |
| `OPENAI_MODEL` | Optional | Default model identifier (e.g., `gpt-4.1-mini`) |
| `GITHUB_TOKEN` | Optional | Increases GitHub API rate limits and enables human-approved remote GitHub write execution |
| `QDRANT_URL` | Optional | Remote Qdrant cluster URL (defaults to local persistent Qdrant storage) |
| `FRONTEND_URL` | Optional | Allowed frontend origin for CORS (defaults to `http://localhost:3000`) |

Never hardcode or commit API keys, tokens, or `.env` files.

---

## 9. Backend Startup Instructions

```bash
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Health check: `http://127.0.0.1:8000/api/v1/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

---

## 10. Frontend Startup Instructions

```bash
cd frontend
npm run dev
```

- Landing page: `http://localhost:3000`
- Command Center dashboard: `http://localhost:3000/dashboard`

If running the backend on an alternate port (for example `8010`), set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8010` before launching Next.js.

---

## 11. API Documentation

Complete endpoint schemas and examples are documented in [API_DOCUMENTATION.md](./API_DOCUMENTATION.md), and interactive Swagger UI is served at `http://127.0.0.1:8000/docs`.

Core REST route groups under `/api/v1`:
- `/health`, `/ai/test`, `/settings` — Platform telemetry, OpenAI status, and masked configuration.
- `/repositories/*` — GitHub/local ingestion, indexing jobs, repository overview, and verified file slices.
- `/chat/*` — Hybrid RAG Q&A, citation verification, and retrieval evaluation.
- `/architecture/*` — Dependency graphs, call graphs, API maps, DB schema relationships, cycles, and Architecture Q&A.
- `/change-intelligence/*` — Diff parsing, AST diffs, impact analysis, and 100-point risk scoring.
- `/bug-detective/*`, `/code-review/*`, `/security/*` — Defect investigation, diff/PR review, and 12-category security scanning.
- `/testing/*` — TestForge AI 2.0 target discovery, test generation, SHA-256 approval, and isolated execution.
- `/onboarding/*` — Grounded developer onboarding guides and learning paths.
- `/agent-mode/*` — Multi-step plan, diff, SHA-256 patch approval, sandbox apply, test execution, and PR preparation.
- `/mcp/*` — Tool discovery and human-gated write approval queue.

---

## 12. Security Considerations

See [SECURITY.md](./SECURITY.md) for the complete threat model and security architecture:

- **Cryptographic Approval Binding**: Both TestForge test executions (`TestApproval`) and Agent Mode patches (`AgentPatchApproval`) bind human approval to exact SHA-256 content hashes. Any unapproved, forged, rejected, or tampered execution is blocked with `HTTP 403`.
- **Human-in-the-Loop External Writes**: All GitHub write operations require explicit human approval through the MCP `ApprovalManager`; CodePilot AI never pushes commits or merges pull requests autonomously.
- **Secret Protection**: Automated regex and prefix redaction strips credentials across logs, error responses, API settings, onboarding output, and Security Auditor reports.
- **CORS & Path Traversal Hardening**: CORS restricts origins to explicit `FRONTEND_URL` and local development hosts; file readers and isolated workspace writers enforce strict path containment.

---

## 13. Testing Instructions

### Backend Test Suite (Pytest)
```bash
cd backend
python -m pytest tests/ -v
```

### Frontend Verification (TypeScript, Lint, Unit Tests, Production Build)
```bash
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
```

See [PRODUCT_STATUS.md](./PRODUCT_STATUS.md) and [ENGINEERING_AUDIT.md](./ENGINEERING_AUDIT.md) for observed verification metrics.

---

## 14. Known Limitations

- **Restricted Subprocess Execution vs. Container Isolation**: When Docker is not running on the host, TestForge AI and CodePilot Agent Mode execute approved Python tests inside a restricted temporary subprocess workspace with stripped environment variables (no `OPENAI_API_KEY` or `GITHUB_TOKEN`), path-traversal guards, 64 KB output caps, and strict timeouts. This is a restricted subprocess sandbox, not kernel-level container isolation (such as Docker/gVisor/Firecracker).
- **OpenAI API Quota Dependency**: Live LLM prose synthesis requires an active OpenAI API key with available billing quota; when unavailable or rate-limited (`HTTP 429`), deterministic local AST, RAG, risk, and patch fallbacks remain operational.
- **Offline Dependency Advisory Catalog**: The Security Auditor evaluates pinned dependencies against a curated deterministic advisory catalog rather than live NVD/OSV API queries.
- **Single-Workspace Workstation Scope**: CodePilot AI is currently designed for local and single-team developer workstations without multi-tenant RBAC/SSO authentication middleware.

---

## 15. Future Development Roadmap

- Full Docker/gVisor container execution backend for polyglot test suites (Node.js, Go, Java, Rust).
- Automated GitHub App webhook synchronization with incremental Qdrant delta indexing.
- Live CVE feed integration (OSV.dev / GitHub Advisory Database API) for continuous dependency auditing.
- Multi-reviewer approval policies, audit log exports, and enterprise SSO/RBAC workspaces.
