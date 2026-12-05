"""
Backend configuration using pydantic-settings.

Loads configuration from environment variables and .env file.
"""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # MongoDB
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "defect_detection"

    # JWT Authentication
    jwt_secret_key: str = "dev-secret-key-change-in-production"
    jwt_secret: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 1440  # 24 hours
    jwt_expiration_hours: int | None = None

    @property
    def effective_jwt_secret(self) -> str:
        return self.jwt_secret or self.jwt_secret_key

    @property
    def effective_jwt_expiration_minutes(self) -> int:
        if self.jwt_expiration_hours is not None:
            return self.jwt_expiration_hours * 60
        return self.jwt_expiration_minutes

    # Application
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # CORS / Frontend Deployment (comma-separated origins, e.g. https://app.vercel.app)
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    frontend_url: str = ""
    cors_origin_regex: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def effective_allowed_origins(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]
        if self.frontend_url:
            clean_fe = self.frontend_url.strip().rstrip("/")
            if clean_fe and clean_fe not in origins:
                origins.append(clean_fe)
        return origins

    # Analysis
    max_repo_size_mb: int = 500
    analysis_timeout_seconds: int = 600
    temp_repos_dir: str = "temp_repos"
    temp_uploads_dir: str = "temp_uploads"
    project_root: str = str(Path(__file__).parent.parent)

    # Models directory
    models_dir: str = str(Path(__file__).parent.parent / "models")

    # ─── LLM Auto-Fix Settings ─────────────────────────────────────────────
    # Set GEMINI_API_KEY in your .env file (free at aistudio.google.com)
    # Or set OPENROUTER_API_KEY (free at openrouter.ai — works even if Google is blocked)
    # Or set OPENAI_API_KEY for GPT-4o-mini
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    openai_api_key: str = ""

    # ─── GitHub Integration Settings ───────────────────────────────────────
    # Optional: set a default GitHub PAT here, or let users pass it per-request.
    # Token needs `repo` scope to create branches, commits, and pull requests.
    # Generate at: https://github.com/settings/tokens
    github_token: str = ""

    @property
    def llm_provider(self) -> str:
        """Returns which LLM provider is configured."""
        if self.gemini_api_key:
            return "gemini"
        if self.openrouter_api_key:
            return "openrouter"
        if self.openai_api_key:
            return "openai"
        return "none"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
