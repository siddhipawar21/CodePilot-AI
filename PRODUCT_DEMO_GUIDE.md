# CodePilot AI — Product Walkthrough & Demo Guide

**Product**: CodePilot AI — *The Intelligence Layer for Software Engineering*  
**Tagline**: Understand. Build. Test. Improve.

---

## Quick Startup

*(Ensure no unrelated server is occupying ports `8000` or `3000`.)*

```powershell
# Terminal 1 — FastAPI Backend
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Next.js Frontend
cd frontend
npm run dev
```

Open **`http://localhost:3000`** (Landing Page) and **`http://localhost:3000/dashboard`** (Command Center).

---

## Guided Five-Minute Product Walkthrough

### 0:00 – 0:45 | Landing Experience & Live Public GitHub Ingestion
1. Open **`http://localhost:3000`**. Inspect the live **`ONLINE · N REPOS`** status badge and click nodes inside the interactive **Live Intelligence Topology** SVG (`rag/retriever.py`, `agent_mode + mcp`).
2. Toggle the **Theme Switcher** (`Obsidian Dark` ↔ `Warm Ivory Light`).
3. Paste a public GitHub URL (for example, `https://github.com/pallets/click`) and click **Analyze a Repository**, or jump directly to already-indexed `pallets/click` or `codepilot-ai/codepilot-ai` inside the **Command Center**.

### 0:45 – 1:35 | Command Center Telemetry & Interactive Architecture Explorer
1. Inspect the **Command Center Overview**: 8 real backend telemetry cards (Repo Health, Indexed Files, AST Chunks, Dependencies, TestForge status, Arch/Diff Risks, Security Audit, Sync SHA) plus the timestamped **Intelligence Activity Feed**.
2. Press **`Ctrl+K`** to open the **Command Palette**, type `Architecture`, and press **Enter**.
3. On **Architecture Explorer**, click any module node to highlight upstream/downstream dependencies (Electric Lime = confirmed AST imports, Signal Cyan = selected links, Warm Amber = inferred flows). Explore **API Map**, **DB Schema**, and **Cycles & Risks**.

### 1:35 – 2:25 | Grounded RAG, Exact Citations & Zero-Hallucination Abstention
1. Open **Repository Intelligence** (`AI Code Assistant`).
2. Ask a codebase question (for example, `"How does Command.main() work in src/click/core.py?"` on `pallets/click` or `"Where is approval enforced?"` on `codepilot-ai/codepilot-ai`).
3. Click a returned citation pill to open the **Source Code Modal** highlighting verified line ranges and extracted AST symbols.
4. Ask an out-of-scope question (`"Where is the Stripe cryptocurrency billing microservice implemented?"`) to verify **honest abstention** (`not_in_repository`, `0` fabricated citations).

### 2:25 – 3:15 | Bug Detective, Security Auditor & Change Intelligence
1. Open **Bug Detective**: review findings separated into `confirmed` vs. `possible_risk`.
2. Open **Security Auditor** and click **Run Security Audit**: inspect deterministic CWE rules, proportional severity distribution, and strictly redacted credentials (`[REDACTED_SECRET]`).
3. Open **Change Intelligence**: inspect the 100-point deterministic risk score breakdown and AST symbol diffing.

### 3:15 – 4:25 | TestForge AI & CodePilot Agent Mode
1. Open **CodePilot Agent Mode** from the top bar.
2. Submit **`"Fix the identified issue and add regression tests."`** and walk through:
   - Grounded RAG context and step-by-step **Implementation Plan**
   - Syntax-highlighted **Unified Diff** and Pre-Flight Security/Bug/Review gate
   - **Approve Patch (SHA-256 Bound)** (tampering invalidates the digest and returns `HTTP 403`)
   - **Apply in Sandbox & Generate Tests** (production files remain untouched)
   - **Approve & Execute Tests** to inspect isolated pytest pass/fail metrics and the Final Task Summary.

### 4:25 – 5:00 | Human-in-the-Loop GitHub MCP Approval Gate
1. Click **Prepare MCP PR Proposal (Human-Gated)** and open **MCP Actions**.
2. Inspect the queued `prepare_pull_request` proposal with its full diff preview and explicit **Approve / Reject** controls—confirming CodePilot AI never pushes commits or merges pull requests without explicit human approval.
