# CodePilot AI — Setup & Installation Guide

## Prerequisites

- **Python**: 3.11+ (tested on Python 3.14.4 on Windows)
- **Node.js**: 18+ & `npm`
- **Git**: Installed and available in `PATH` (used for repository change intelligence and local repo ingestion)
- **Docker** *(optional)*: Only needed if running containerized Qdrant or Docker-based test isolation; local persistent Qdrant and restricted subprocess sandbox work out of the box.

## 1. Environment Variables

Copy `.env.example` into `backend/.env`:

```bash
cp .env.example backend/.env
```

Recommended `backend/.env` keys (never commit real secrets):

```env
APP_ENV=development
DATABASE_URL=sqlite:///./codepilot.db
FRONTEND_URL=http://localhost:3000
OPENAI_API_KEY=            # Optional: OpenAI Responses API key
OPENAI_MODEL=gpt-4.1-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
GITHUB_TOKEN=              # Optional: GitHub PAT for higher rate limits & approved write ops
QDRANT_URL=                # Leave blank for local Qdrant storage
```

## 2. Backend Setup

```bash
cd backend
pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify health endpoint:
```bash
curl http://127.0.0.1:8000/api/v1/health
```

## 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Access the application at `http://localhost:3000` (Dashboard at `http://localhost:3000/dashboard`).

## 4. Running Automated Verification Suites

```bash
# Backend full test suite
cd backend
python -m pytest tests/ -v

# Frontend typecheck, unit tests & production build
cd ../frontend
npm run typecheck
npm test
npm run build
```
