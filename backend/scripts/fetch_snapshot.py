"""
Fetch a public GitHub repository through CodePilot AI's own loader and cache it as a JSON snapshot.

Usage (from repo root):
    python backend/scripts/fetch_snapshot.py https://github.com/pallets/click --max-files 300

The snapshot is stored under backend/eval_data/snapshots/ so RAG evaluation runs are repeatable
without re-downloading, and so the exact commit SHA and file contents under test are recorded.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import validate_github_url  # noqa: E402
from app.ingestion.repository_loader import RepositoryLoader  # noqa: E402


def snapshot_path(owner: str, repo: str) -> Path:
    return BACKEND_DIR / "eval_data" / "snapshots" / f"{owner}__{repo}.json"


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--max-files", type=int, default=300)
    args = parser.parse_args()

    normalized, owner, repo = validate_github_url(args.url)
    data = await RepositoryLoader().load_repository(normalized, max_files=args.max_files)
    out = snapshot_path(owner, repo)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data), encoding="utf-8")

    meta = data["metadata"]
    print(f"Snapshot saved: {out}")
    print(f"Repository: {meta['full_name']} @ {meta['default_branch']} ({meta['latest_commit_sha']})")
    print(f"Files: {len(data['files'])}  Languages: {meta['languages']}")


if __name__ == "__main__":
    asyncio.run(main())
