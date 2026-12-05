import logging
import re
import sys
from datetime import datetime, timezone

SECRET_REDACT_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_*-]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9*]{12,}"),
    re.compile(r"github_pat_[A-Za-z0-9_*]{12,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._*-]{8,}", re.IGNORECASE),
]


def redact_log_text(text: str) -> str:
    """Ensure API keys or bearer tokens are never emitted in terminal logs or error strings."""
    if not text:
        return ""
    sanitized = str(text)
    for pattern in SECRET_REDACT_PATTERNS:
        sanitized = pattern.sub("[REDACTED_SECRET]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_log_text(str(record.msg))
        if record.args:
            record.args = tuple(redact_log_text(str(a)) for a in record.args)
        return True


class StructuredFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        level = record.levelname
        name = record.name
        msg = redact_log_text(record.getMessage())
        return f"[{ts}] [{level}] [{name}] {msg}"


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("codepilot")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.StreamHandler(sys.stdout)
        handler.addFilter(SecretRedactingFilter())
        handler.setFormatter(StructuredFormatter())
        logger.addHandler(handler)
    return logger


logger = setup_logging()
