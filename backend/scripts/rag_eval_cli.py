"""
RAG evaluation CLI (repeatable, offline once a snapshot exists).

    python backend/scripts/rag_eval_cli.py index  pallets/click           # index the cached snapshot into the eval DB
    python backend/scripts/rag_eval_cli.py ask    pallets/click "Where is the Command class defined?"
    python backend/scripts/rag_eval_cli.py eval   pallets/click           # run the dataset, write a JSON report

The evaluation database is isolated (backend/eval_data/eval.db) and never touches the app database.
Snapshots are created by `fetch_snapshot.py` (network needed once).
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
EVAL_DIR = BACKEND_DIR / "eval_data"
DEFAULT_DB = EVAL_DIR / "eval.db"


def _bootstrap_env(db_path: Path, use_openai: bool) -> None:
    # Must run before importing app.* so settings pick up the isolated database.
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    if not use_openai:
        # Deterministic, key-free mode: local embeddings + grounded synthesis. Reproducible results.
        os.environ["FORCE_OFFLINE_AI"] = "1"


def _split_repo(arg: str):
    owner, repo = arg.split("/", 1)
    return owner, repo


def cmd_index(owner: str, repo: str) -> None:
    from app.core.database import Base, SessionLocal, engine
    from app.ingestion.indexer import repository_indexer
    from app.models.repository import IndexingJob, Repository

    snap = EVAL_DIR / "snapshots" / f"{owner}__{repo}.json"
    if not snap.exists():
        raise SystemExit(f"Snapshot missing: {snap}. Run fetch_snapshot.py first.")
    data = json.loads(snap.read_text(encoding="utf-8"))
    meta = data["metadata"]

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        repository = db.query(Repository).filter(Repository.full_name == meta["full_name"]).first()
        if not repository:
            repository = Repository(
                name=meta["name"], owner=meta["owner"], full_name=meta["full_name"], url=meta["url"], status="indexing"
            )
            db.add(repository)
            db.commit()
            db.refresh(repository)
        job = IndexingJob(repository_id=repository.id, status="running", stage="indexing", logs=[])
        db.add(job)
        db.commit()
        db.refresh(job)
        repository_indexer.index_loaded_repository(db=db, repository=repository, job=job, loaded_data=data)
        print(f"Indexed {meta['full_name']} @ {meta['latest_commit_sha']}: "
              f"{repository.file_count} files, {repository.chunk_count} chunks (repository_id={repository.id})")
    finally:
        db.close()


def _get_repo(db, owner: str, repo: str):
    from app.models.repository import Repository

    r = db.query(Repository).filter(Repository.full_name.ilike(f"{owner}/{repo}")).first()
    if not r:
        raise SystemExit(f"{owner}/{repo} is not indexed in the eval DB. Run the `index` command first.")
    return r


def cmd_ask(owner: str, repo: str, question: str) -> None:
    from app.agents.orchestrator import orchestrator
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        repository = _get_repo(db, owner, repo)
        res = orchestrator.answer_repository_question(db=db, repository=repository, question=question)
        diag = res["retrieval_diagnostics"]
        print(f"status={res['verification_status']} retrieval={res['retrieval_status']} "
              f"abstention={res['abstention_reason']} mode={res['generation_mode']} latency={res['latency_ms']}ms")
        print(f"evidence={diag['evidence_score']} vocab={diag['vocabulary_coverage']} "
              f"targeted={diag['fallback_search_used']} identifiers={diag['identifiers']} missing={diag['missing_terms']}")
        print("citations:", [(c['file_path'], c['start_line'], c['end_line'], c['symbol_name']) for c in res["citations"]])
        print("-" * 80)
        print(res["answer"])
    finally:
        db.close()


def cmd_eval(owner: str, repo: str, top_k: int) -> None:
    from app.core.config import settings
    from app.core.database import SessionLocal
    from app.rag.evaluation import retrieval_evaluator

    db = SessionLocal()
    try:
        repository = _get_repo(db, owner, repo)
        report = retrieval_evaluator.run_evaluation(db, repository, top_k=top_k)
        out_dir = BACKEND_DIR / "eval_reports"
        out_dir.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = out_dir / f"{owner}__{repo}__{stamp}.json"
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        latest = out_dir / f"{owner}__{repo}__latest.json"
        latest.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Report written: {out}")
        print(json.dumps(report["summary_metrics"], indent=2))
        print(f"Generation mode: {report.get('generation_modes')}  Embedding mode: {report.get('embedding_mode')}")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["index", "ask", "eval"])
    parser.add_argument("repo", help="owner/name, e.g. pallets/click")
    parser.add_argument("question", nargs="?")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument(
        "--use-openai",
        action="store_true",
        help="Use OPENAI_API_KEY from backend/.env (embeddings + Responses API answers). Default is offline/deterministic.",
    )
    args = parser.parse_args()

    _bootstrap_env(Path(args.db), args.use_openai)
    owner, repo = _split_repo(args.repo)
    if args.command == "index":
        cmd_index(owner, repo)
    elif args.command == "ask":
        if not args.question:
            raise SystemExit("ask requires a question")
        cmd_ask(owner, repo, args.question)
    else:
        cmd_eval(owner, repo, args.top_k)


if __name__ == "__main__":
    main()
