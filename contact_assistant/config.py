"""All configuration comes from environment variables. No settings live in code or the repo."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Storage: any SQLAlchemy URL. SQLite by default; Postgres via
    # postgresql+psycopg://user:pass@host:5432/db
    database_url: str = "sqlite:///contact_reports.db"
    # Optional Claude engine
    anthropic_api_key: str | None = field(default=None, repr=False)
    claude_model: str = "claude-opus-5-5"
    # Optional Airtable sync
    airtable_token: str | None = field(default=None, repr=False)
    airtable_base_id: str | None = None
    airtable_table: str = "Contact Reports"
    airtable_max_retries: int = 4
    # Review policy
    review_threshold: float = 0.7
    # Logging
    log_level: str = "INFO"
    log_json: bool = True

    @property
    def claude_enabled(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def airtable_enabled(self) -> bool:
        return bool(self.airtable_token and self.airtable_base_id)

    @property
    def storage_backend(self) -> str:
        return self.database_url.split(":", 1)[0].split("+", 1)[0]


def load_settings() -> Settings:
    """Read settings from the environment. Called at startup and in tests."""
    legacy_db = os.environ.get("CONTACT_DB")  # kept for backward compatibility
    return Settings(
        database_url=os.environ.get("DATABASE_URL") or (f"sqlite:///{legacy_db}" if legacy_db else Settings.database_url),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
        claude_model=os.environ.get("CLAUDE_MODEL", Settings.claude_model),
        airtable_token=os.environ.get("AIRTABLE_TOKEN") or None,
        airtable_base_id=os.environ.get("AIRTABLE_BASE_ID") or None,
        airtable_table=os.environ.get("AIRTABLE_TABLE", Settings.airtable_table),
        airtable_max_retries=int(os.environ.get("AIRTABLE_MAX_RETRIES", Settings.airtable_max_retries)),
        review_threshold=float(os.environ.get("REVIEW_THRESHOLD", Settings.review_threshold)),
        log_level=os.environ.get("LOG_LEVEL", Settings.log_level).upper(),
        log_json=_bool("LOG_JSON", True),
    )
