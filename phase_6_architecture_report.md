# Phase 6 Report — Architecture Intelligence Explorer

**Status**: **VERIFIED**  
**Automated Tests**: `backend/tests/test_architecture_intelligence.py` — **2 / 2 PASSED**

## Implemented Components

1. **Architecture Intelligence Engine** (`backend/app/architecture/analyzer.py`, `backend/app/agents/repository_agent.py`):
   - **Module Dependency Graph**: Resolves Python dotted imports and TypeScript/JS relative & `@/` imports into confirmed AST edges, clearly separating them from inferred cross-layer boundaries.
   - **Function Call Graph**: Reuses `TreeSitterEngine` and `CrossFileSymbolResolver` to distinguish confirmed direct calls vs inferred calls with call-site line numbers.
   - **Class Inheritance Graph**: Extracts Python and TypeScript/JS inheritance hierarchies.
   - **API Endpoint Map**: Extracts FastAPI, Flask, and Express route decorators with HTTP methods, paths, handler functions, and exact line numbers.
   - **Frontend-to-Backend Connection Map**: Matches static `fetch`/`axios`/`request` URL paths to discovered backend route handlers, labeling exact matches as `confirmed` vs unresolved/dynamic calls.
   - **Database Relationship Map**: Parses SQLAlchemy `__tablename__`, columns, `ForeignKey`, and `relationship` definitions.
   - **Circular Dependency Detector**: Deterministic DFS cycle finder returning deduplicated import cycle chains.
   - **Architecture Risk Identification**: Flags circular dependencies, model-to-API layer violations, and high-coupling god modules.
   - **Natural-Language Architecture Q&A**: Reuses hybrid RAG `orchestrator` + verified architectural snapshot (`POST /api/v1/architecture/{repo_id}/ask`).
2. **Interactive React Flow Explorer** (`frontend/src/components/ArchitectureView.tsx`):
   - Supports zoom, pan, minimap, live node/symbol search, click-to-highlight upstream & downstream dependencies, file source inspection modal, 8 specialized views (Modules, Calls, Classes, APIs, Frontend↔Backend, DB Schema, Cycles & Risks, Ask Architecture AI).

## Known Limitations
- Dynamic runtime imports (`importlib.import_module`) and template-computed HTTP URLs cannot always be statically matched and are explicitly labeled as inferred/unresolved rather than fabricated.
