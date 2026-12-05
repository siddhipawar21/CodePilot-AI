from collections import Counter
from typing import Any, Dict, List

from app.core.security import validate_github_url
from app.ingestion.github_client import GitHubClient
from app.ingestion.language_detector import detect_frameworks, detect_module_role, is_important_file


class RepositoryLoader:
    """Loads repository metadata, folder hierarchy, language distribution, and raw files."""

    def __init__(self, github_client: GitHubClient | None = None):
        self.client = github_client or GitHubClient()

    async def load_repository(self, url: str, max_files: int = 120) -> Dict[str, Any]:
        normalized_url, owner, repo = validate_github_url(url)
        metadata = await self.client.get_repository_metadata(owner, repo)
        branch = metadata.get("default_branch", "main")
        raw_files = await self.client.fetch_repository_files(owner, repo, branch=branch, max_files=max_files)

        # Compute language distribution by byte count
        lang_bytes: Counter[str] = Counter()
        total_bytes = 0
        important_files: List[str] = []

        for f in raw_files:
            lang = f["language"]
            sz = max(1, f["size_bytes"])
            lang_bytes[lang] += sz
            total_bytes += sz
            f["is_important"] = is_important_file(f["file_path"])
            f["module_role"] = detect_module_role(f["file_path"])
            if f["is_important"]:
                important_files.append(f["file_path"])

        languages_pct: Dict[str, float] = {}
        if total_bytes > 0:
            for lang, count in lang_bytes.most_common():
                languages_pct[lang] = round((count / total_bytes) * 100.0, 1)

        primary_lang = metadata.get("primary_language")
        if (not primary_lang or primary_lang == "Unknown") and lang_bytes:
            primary_lang = lang_bytes.most_common(1)[0][0]

        frameworks = detect_frameworks(raw_files)
        folder_tree = self._build_folder_tree([f["file_path"] for f in raw_files])

        return {
            "metadata": {
                **metadata,
                "url": normalized_url,
                "primary_language": primary_lang or "Unknown",
                "languages": languages_pct,
                "frameworks": frameworks,
                "file_count": len(raw_files),
                "important_files": important_files[:25],
                "folder_tree": folder_tree,
            },
            "files": raw_files,
        }

    def _build_folder_tree(self, file_paths: List[str]) -> List[Dict[str, Any]]:
        """Build a clean hierarchical tree representation of indexed files."""
        root: Dict[str, Any] = {}
        for path in sorted(file_paths):
            parts = path.replace("\\", "/").split("/")
            curr = root
            for idx, part in enumerate(parts):
                is_file = idx == len(parts) - 1
                if part not in curr:
                    curr[part] = {
                        "name": part,
                        "path": "/".join(parts[: idx + 1]),
                        "type": "file" if is_file else "directory",
                        "children": {},
                    }
                curr = curr[part]["children"]

        def _serialize(node_map: Dict[str, Any]) -> List[Dict[str, Any]]:
            items = list(node_map.values())
            items.sort(key=lambda x: (0 if x["type"] == "directory" else 1, x["name"].lower()))
            out = []
            for item in items:
                entry: Dict[str, Any] = {
                    "name": item["name"],
                    "path": item["path"],
                    "type": item["type"],
                }
                if item["type"] == "directory":
                    entry["children"] = _serialize(item["children"])
                out.append(entry)
            return out

        return _serialize(root)
