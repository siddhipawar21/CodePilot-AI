# CodePilot AI — System Architecture

## 1. High-Level Architectural Overview

CodePilot AI uses a decoupled two-tier full-stack architecture with modular domain engines, SQLAlchemy/Alembic relational persistence, and Qdrant semantic vector indexing.

- **Frontend (`frontend/`)**: Next.js 14 App Router single-workspace dashboard (`DashboardWorkspace.tsx`) providing 13 integrated developer views, an interactive `@xyflow/react` Architecture Explorer, syntax-highlighted diff viewers, and a clickable citation Source Code Modal (`SourceCodeModal.tsx`).
- **Backend (`backend/app/`)**: FastAPI application exposing REST endpoints under `/api/v1/*`, protected by rate-limiting middleware (`RateLimitMiddleware`), Pydantic request validation, path canonicalization, and secret redaction (`app/core/security.py`).
- **Persistence**:
  - **SQLite (`backend/codepilot.db`)** managed via **Alembic** migrations (`backend/alembic/versions/`).
  - **Qdrant Vector Store** storing code chunk embeddings alongside BM25 lexical search for hybrid retrieval.

## 2. Core Engines & Data Flow

| Layer | Module Path | Responsibility |
|---|---|---|
| **Ingestion & AST** | `backend/app/ingestion/` | GitHub/local loader, secret-excluding file filter, 10-language Tree-sitter AST engine, code-aware chunker, cross-file symbol resolver. |
| **Hybrid RAG** | `backend/app/rag/` | Vector + BM25 + exact symbol retrieval, multi-hop call-flow expansion, citation verification against stored source files, grounded answer synthesis. |
| **Architecture Intelligence** | `backend/app/architecture/` | Module dependency graph, cross-file call graph, class inheritance, API endpoint map, frontend↔backend HTTP match map, ORM DB schema map, DFS circular dependency detector, architecture risks, and Architecture Q&A. |
| **Change Intelligence** | `backend/app/change_intelligence/` | Unified git diff engine, AST symbol diff, multi-hop impact analyzer, deterministic 100-point risk scorer, differential bug scanner, TestForge test selector, doc drift detector, AI report generator. |
| **Bug Detective** | `backend/app/bug_detective/` | Multi-language static/AST bug detection, stack-trace frame correlation, user-described bug investigation, confirmed-vs-possible-risk classification. |
| **Code Review Agent** | `backend/app/code_review/` | File, multi-file, diff, and PR review engine with quality scoring and human-gated PR proposal generation. |
| **TestForge AI 2.0** | `backend/app/testing/` | Coverage gap analyzer, multi-type test generator, cryptographic `TestApproval` enforcement, isolated temporary workspace runner, 8-way failure diagnostician, regression impact analyzer, test quality auditor. |
| **AI Security Auditor** | `backend/app/security_auditor/` | Deterministic 12-category vulnerability scanner with CWE mapping, curated CVE dependency advisories, and strict secret redaction. |
| **Developer Onboarding** | `backend/app/agents/onboarding_agent.py` | 13-pillar grounded onboarding guide generator across 5 learning paths + embedded RAG Q&A. |
| **CodePilot Agent Mode** | `backend/app/agent_mode/` | End-to-end natural-language task planner, multi-file diff generator, pre-flight security/bug/review gate, SHA-256 bound human patch approval, isolated workspace applicator, TestForge regression runner, and MCP PR proposer. |
| **MCP & Approvals** | `backend/app/mcp/` | MCP server tool registry, GitHub read/write tools, and `ApprovalManager` enforcing human review before any external write. |

## 3. Database Schema (Alembic Managed)

Current Alembic head: **`5c901b87240b`** (`c3b1c673f2c7` → `5c901b87240b`).

Key tables:
- `repositories`, `repository_files`, `code_chunks`, `indexing_jobs`, `repository_sync_events`
- `conversations`, `messages`, `citations`, `onboarding_guides`
- `test_executions`, `test_results`, `test_coverage_reports`, `test_approvals`
- `code_reviews`, `github_actions`, `approval_requests`
- `change_analysis_records` (Phase 5)
- `security_audit_records` (Phase 7)
- `agent_tasks`, `agent_patch_approvals` (Phase 9)

## 4. Relationship Truthfulness Policy

Across Architecture Explorer, Change Intelligence, and RAG answers, CodePilot AI strictly separates:
- **Confirmed / Verified Facts**: Directly parsed from Tree-sitter AST imports, decorators, SQLAlchemy `ForeignKey` declarations, or exact static URL-to-route matches.
- **Inferred Relationships**: Heuristic cross-layer boundaries or global symbol-name matches, always visually labeled as `Inferred` (dashed amber edges / `[Inferred]` badges).
