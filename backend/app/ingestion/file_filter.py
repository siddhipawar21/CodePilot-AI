from pathlib import Path
from typing import Tuple

from app.core.config import settings
from app.core.security import contains_secret_material

IGNORED_DIRS = {
    ".git",
    ".github",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".next",
    "dist",
    "build",
    "out",
    "target",
    "vendor",
    "coverage",
    ".idea",
    ".vscode",
    "qdrant_storage",
    "isolated_workspaces",
}

IGNORED_FILENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Pipfile.lock",
    "cargo.lock",
    "go.sum",
    ".DS_Store",
    "Thumbs.db",
}

SECRET_FILE_PATTERNS = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets.yaml",
    "secrets.json",
}

SECRET_EXTENSIONS = {
    ".pem",
    ".key",
    ".pfx",
    ".p12",
    ".crt",
    ".der",
    ".keystore",
}

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".svg",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".rar",
    ".7z",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".pyc",
    ".pyo",
    ".pyd",
    ".whl",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".mp3",
    ".mp4",
    ".mov",
    ".avi",
    ".db",
    ".sqlite",
    ".sqlite3",
}


def should_index_file(
    file_path: str,
    size_bytes: int = 0,
    content: str = "",
) -> Tuple[bool, str]:
    """
    Determine whether a repository file should be indexed.
    Returns (allowed, reason).
    """
    normalized = file_path.replace("\\", "/").strip("/")
    if not normalized:
        return False, "empty_path"

    parts = normalized.split("/")
    for part in parts[:-1]:
        if part in IGNORED_DIRS or part.startswith(".git"):
            return False, f"ignored_directory:{part}"

    filename = parts[-1]
    lower_name = filename.lower()

    if filename in IGNORED_FILENAMES:
        return False, "generated_lockfile"

    if lower_name in SECRET_FILE_PATTERNS or lower_name.startswith(".env."):
        return False, "secret_or_env_file"

    if lower_name.endswith(".min.js") or lower_name.endswith(".min.css") or lower_name.endswith(".map"):
        return False, "minified_or_generated"

    ext = Path(filename).suffix.lower()
    if ext in SECRET_EXTENSIONS:
        return False, "secret_extension"

    if ext in BINARY_EXTENSIONS:
        return False, "binary_extension"

    if size_bytes > settings.MAX_FILE_SIZE_BYTES:
        return False, "oversized_file"

    if content:
        if "\x00" in content[:1024]:
            return False, "binary_content"
        if contains_secret_material(content):
            return False, "contains_secret_key"

    return True, "accepted"
