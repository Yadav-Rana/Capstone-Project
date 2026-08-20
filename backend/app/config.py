"""Settings - read from the GLOBAL repo-root .env (single source of truth,
gitignored), with backend/.env as an optional local override. Extra keys in
the env file (e.g. GEMINI_API_KEY) are ignored here, not errors.

APP_ENV picks the database: dev -> DB_URL_DEV (Neon pooled endpoint),
prod -> DB_URL (Neon direct endpoint). Passwords live embedded in the URLs.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # later files override earlier ones
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["dev", "prod"] = "dev"
    db_url: str = ""
    db_url_dev: str = ""
    # Gemini (precision extraction path). Key lookup order matches the vlm
    # bench runner: GEMINI_API_KEY env / .env -> ~/.gemini/api_key fallback
    # (resolved in vlm/engines.py, never stored in the repo). The daily limit
    # is the MEASURED free tier: 20 requests/day/model (vlm/README.md 5c).
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.7-flash"
    gemini_daily_limit: int = 20
    # which engine POST /reports/{id}/extract runs. "stub" is the canned
    # no-network engine for dev/E2E testing - never spends real quota.
    extract_engine: Literal["gemini", "stub"] = "gemini"
    # run extraction automatically when ingestion finishes (default off so
    # test uploads don't silently burn the 20/day precision quota)
    auto_extract: bool = False
    # stub engine knobs - a unique STUB_MODEL per test run gives the run a
    # fresh quota_ledger row, keeping quota tests repeatable within one day
    stub_model: str = "stub-v1"
    stub_daily_limit: int = 1_000_000
    # local file storage root (uploads + rendered page images); swap to a
    # volume/object store at deploy time by pointing DATA_DIR elsewhere
    data_dir: Path = BACKEND_DIR / "data"

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL (psycopg3 driver) for the selected environment."""
        url = self.db_url if self.app_env == "prod" else (self.db_url_dev or self.db_url)
        if not url:
            raise RuntimeError(
                "no database URL configured - set DB_URL / DB_URL_DEV in the "
                "repo-root .env")
        return url.replace("postgresql://", "postgresql+psycopg://", 1)

    @property
    def is_pooled(self) -> bool:
        """Neon's PgBouncer endpoints carry '-pooler' in the host; server-side
        prepared statements must be disabled on them."""
        return "-pooler" in self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
