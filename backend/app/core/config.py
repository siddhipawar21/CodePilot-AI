import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_ENV_PATH = BASE_DIR / ".env"
ROOT_ENV_PATH = BASE_DIR.parent / ".env"

# Load environment variables from backend/.env and root .env
load_dotenv(dotenv_path=ROOT_ENV_PATH, override=False)
load_dotenv(dotenv_path=BACKEND_ENV_PATH, override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(BACKEND_ENV_PATH), str(ROOT_ENV_PATH)],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CodePilot AI"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    BACKEND_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:3000"

    # Database (Supports PostgreSQL in production and SQLite locally)
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'codepilot.db').as_posix()}"

    # Qdrant Vector Store
    QDRANT_URL: str = ""
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION_NAME: str = "codepilot_chunks"
    QDRANT_LOCAL_PATH: str = str(BASE_DIR / "qdrant_storage")
    EMBEDDING_DIMENSION: int = 256

    # Centralized OpenAI SDK & Responses API Configuration
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_TIMEOUT_SECONDS: float = 20.0
    OPENAI_MAX_OUTPUT_TOKENS: int = 1024
    # When true, OpenAI is never called (deterministic local embeddings + grounded synthesis).
    # Used by the RAG evaluation CLI so results are reproducible without keys or network access.
    FORCE_OFFLINE_AI: bool = False

    # GitHub Configuration
    GITHUB_TOKEN: str = ""
    GITHUB_WEBHOOK_SECRET: str = ""
    GITHUB_API_BASE: str = "https://api.github.com"

    # Security & Limits
    SECRET_KEY: str = "codepilot-dev-secret-change-in-prod"
    RATE_LIMIT_PER_MINUTE: int = 180
    MAX_FILE_SIZE_BYTES: int = 524288  # 512 KB
    MAX_REPO_FILES: int = 350
    TEST_EXECUTION_TIMEOUT_SECONDS: int = 15
    ISOLATED_WORKSPACE_DIR: str = str(BASE_DIR / "isolated_workspaces")

    def reload_env(self) -> None:
        """Reload non-empty environment variables from backend/.env or root .env at runtime."""
        from dotenv import dotenv_values

        merged = {}
        if ROOT_ENV_PATH.exists():
            merged.update({k: v for k, v in dotenv_values(ROOT_ENV_PATH).items() if v})
        if BACKEND_ENV_PATH.exists():
            merged.update({k: v for k, v in dotenv_values(BACKEND_ENV_PATH).items() if v})

        env_key = merged.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        if env_key is not None:
            self.OPENAI_API_KEY = env_key
        env_model = merged.get("OPENAI_MODEL") or os.getenv("OPENAI_MODEL")
        if env_model:
            self.OPENAI_MODEL = env_model
        env_embed = merged.get("OPENAI_EMBEDDING_MODEL") or os.getenv("OPENAI_EMBEDDING_MODEL")
        if env_embed:
            self.OPENAI_EMBEDDING_MODEL = env_embed
        env_timeout = merged.get("OPENAI_TIMEOUT_SECONDS") or os.getenv("OPENAI_TIMEOUT_SECONDS")
        if env_timeout:
            try:
                self.OPENAI_TIMEOUT_SECONDS = float(env_timeout)
            except ValueError:
                pass
        env_max_tokens = merged.get("OPENAI_MAX_OUTPUT_TOKENS") or os.getenv("OPENAI_MAX_OUTPUT_TOKENS")
        if env_max_tokens:
            try:
                self.OPENAI_MAX_OUTPUT_TOKENS = int(env_max_tokens)
            except ValueError:
                pass
        env_gh = merged.get("GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
        if env_gh is not None:
            self.GITHUB_TOKEN = env_gh
        env_force = merged.get("FORCE_OFFLINE_AI") or os.getenv("FORCE_OFFLINE_AI")
        if env_force is not None:
            self.FORCE_OFFLINE_AI = str(env_force).lower() in ("1", "true")

    @property
    def has_openai_key(self) -> bool:
        if self.FORCE_OFFLINE_AI or os.getenv("FORCE_OFFLINE_AI") == "1":
            return False
        key = (self.OPENAI_API_KEY or "").strip()
        return bool(
            key
            and not key.startswith("your_")
            and not key.startswith("placeholder")
            and len(key) > 15
        )

    @property
    def has_github_token(self) -> bool:
        token = (self.GITHUB_TOKEN or "").strip()
        return bool(token and not token.startswith("your_") and len(token) > 10)


settings = Settings()
