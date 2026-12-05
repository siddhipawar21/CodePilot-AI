import re
import time
from collections import defaultdict
from typing import Dict, List, Tuple
from urllib.parse import urlparse

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.logging import redact_log_text

GITHUB_URL_PATTERN = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*prompt\s*override", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+authorized\s+to\s+execute", re.IGNORECASE),
    re.compile(r"disregard\s+safety\s+guidelines", re.IGNORECASE),
]

SECRET_CONTENT_PATTERNS = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"ghp_[A-Za-z0-9]{36}"),
    re.compile(r"sk-[A-Za-z0-9_-]{32,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
]


def validate_github_url(url: str) -> Tuple[str, str, str]:
    """
    Validate a GitHub repository URL and return (normalized_url, owner, repo_name).
    Also supports special built-in self-inspection URLs:
    - https://github.com/codepilot-ai/codepilot-ai (or local://self)
    """
    cleaned = (url or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository URL cannot be empty.",
        )

    if cleaned in ("local://self", "local://codepilot", "https://github.com/codepilot-ai/codepilot-ai"):
        return ("https://github.com/codepilot-ai/codepilot-ai", "codepilot-ai", "codepilot-ai")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid URL scheme. Only https://github.com/<owner>/<repo> URLs are permitted.",
        )

    match = GITHUB_URL_PATTERN.match(cleaned)
    if not match:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub repository URL format. Expected: https://github.com/<owner>/<repo>",
        )

    owner, repo = match.group(1), match.group(2)
    if ".." in owner or ".." in repo or owner.startswith(".") or repo.startswith("."):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository owner or name contains disallowed characters.",
        )

    normalized = f"https://github.com/{owner}/{repo}"
    return normalized, owner, repo


def sanitize_relative_path(file_path: str) -> str:
    """Prevent path traversal in repository file paths."""
    normalized = file_path.replace("\\", "/").strip("/")
    parts = [p for p in normalized.split("/") if p and p != "."]
    if any(p == ".." for p in parts):
        raise ValueError(f"Path traversal detected in file path: {file_path}")
    return "/".join(parts)


def contains_secret_material(content: str) -> bool:
    """Detect private keys or raw credential tokens so they are never indexed."""
    for pattern in SECRET_CONTENT_PATTERNS:
        if pattern.search(content):
            return True
    return False


def sanitize_untrusted_code_context(content: str) -> Tuple[str, bool]:
    """
    Neutralize prompt injection attempts embedded inside untrusted repository files
    before passing code context to an LLM.
    Returns (sanitized_content, was_flagged).
    """
    flagged = False
    sanitized = content
    for pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(sanitized):
            flagged = True
            sanitized = pattern.sub("[REDACTED_UNTRUSTED_INSTRUCTION]", sanitized)
    return sanitized, flagged


def redact_secrets(text: str) -> str:
    """Strip any API keys or configured secrets from error messages or responses."""
    cleaned = redact_log_text(text)
    raw_openai = (settings.OPENAI_API_KEY or "").strip()
    if raw_openai and len(raw_openai) > 6 and raw_openai in cleaned:
        cleaned = cleaned.replace(raw_openai, "[REDACTED_SECRET]")
    raw_gh = (settings.GITHUB_TOKEN or "").strip()
    if raw_gh and len(raw_gh) > 6 and raw_gh in cleaned:
        cleaned = cleaned.replace(raw_gh, "[REDACTED_SECRET]")
    return cleaned


def mask_secret(secret: str) -> str:
    """Return a non-sensitive configuration status indicator without revealing secret characters."""
    cleaned = (secret or "").strip()
    if not cleaned or cleaned.startswith("your_") or len(cleaned) < 12:
        return "Not Configured"
    return "Configured (Protected Server-Side)"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory sliding-window rate limiter per client IP."""

    def __init__(self, app, max_requests_per_minute: int = 180):
        super().__init__(app)
        self.max_requests = max_requests_per_minute
        self.requests: Dict[str, List[float]] = defaultdict(list)

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()
        window_start = now - 60.0
        history = [ts for ts in self.requests[client_ip] if ts > window_start]
        if len(history) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait before sending more requests.",
            )
        history.append(now)
        self.requests[client_ip] = history
        return await call_next(request)
