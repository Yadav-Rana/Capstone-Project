"""Settings - read from backend/.env (single source of truth, gitignored).
Every component owns its env file (frontend/.env.local, vlm/.env) - this is
the backend's, and the ONLY one Docker injects (compose env_file). Extra
keys in the env file are ignored here, not errors.

APP_ENV picks the database: dev -> DB_URL_DEV (Neon pooled endpoint),
prod -> DB_URL (Neon direct endpoint). Passwords live embedded in the URLs.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


def derive_auth_url(db_url: str) -> str:
    """Neon Auth server for the branch a DB URL points at: same endpoint id
    and region, host prefix `neonauth`, path `/<db>/auth`. Verified against
    both branches on 2026-08-21 (e.g. ep-x.c-11.us-east-1.aws.neon.tech ->
    https://ep-x.neonauth.c-11.us-east-1.aws.neon.tech/neondb/auth)."""
    u = urlsplit(db_url)
    endpoint, _, region = (u.hostname or "").partition(".")
    endpoint = endpoint.removesuffix("-pooler")
    db = u.path.lstrip("/")
    if not (endpoint.startswith("ep-") and region.endswith("neon.tech") and db):
        raise RuntimeError(
            "cannot derive the Neon Auth URL from the DB URL - set "
            "NEON_AUTH_URL / NEON_AUTH_URL_DEV explicitly")
    return f"https://{endpoint}.neonauth.{region}/{db}/auth"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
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
    # the backup model (app/extract.py): a page the main model could not
    # read - down after its retries, an unusable answer, or its daily quota
    # spent - goes to this one, on its own daily quota. Same provider and
    # key, a different model (so a per-model overload or quota does not hit
    # both). Empty = no backup. Benchmarked on the same 12 pages as the main
    # model before being chosen (vlm/README.md).
    # A comma-separated list makes a ladder, tried in order, each model on
    # its own free daily quota: 2026-12-04 both 3.7 and 3.5 answered 503
    # "high demand" for an hour, so one backup was not enough. 3.5 and 3.8
    # are benchmarked (vlm/README.md 5c); 3.6 is not - the contract and the
    # user's check still judge every read, whichever model made it.
    extract_fallback_model: str = "gemini-3.5-flash,gemini-3.8-flash,gemini-3.6-flash"
    extract_fallback_daily_limit: int = 20
    # run extraction automatically when ingestion finishes (default off so
    # test uploads don't silently burn the 20/day precision quota)
    auto_extract: bool = False
    # recovery sweep (app/recovery.py): a page 'extracting' or a report
    # 'processing' for longer than this is considered stranded by a crash.
    # Must exceed the longest legitimate engine call (Gemini: 300 s).
    stale_after_s: int = 900
    recovery_interval_s: int = 60
    # stub engine knobs - a unique STUB_MODEL per test run gives the run a
    # fresh quota_ledger row, keeping quota tests repeatable within one day
    stub_model: str = "stub-v1"
    stub_daily_limit: int = 1_000_000
    # test knobs for the backup path: the main stub fails every call
    # (as if the service were down), and the backup stub's model name
    stub_fail: bool = False
    stub_fallback_model: str = ""
    # Neon Auth (app/auth.py). One auth server PER BRANCH, so it follows
    # APP_ENV like the DB URL; derived from the DB endpoint unless set.
    neon_auth_url: str = ""
    neon_auth_url_dev: str = ""
    # "jwt" verifies Neon Auth bearer tokens (the only mode prod accepts);
    # "header" trusts X-User-Id for local curl/Swagger poking - startup
    # refuses it under APP_ENV=prod
    auth_mode: Literal["jwt", "header"] = "jwt"
    # browser origins allowed to call the API directly (the Next.js dev
    # server by default; the Vercel URL at deploy time). Comma-separated.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # prediction layer (PLAN.md section 7). One engine today; the learned
    # tier (extended scope) adds a "learned" literal the way stub did.
    prediction_engine: Literal["deterministic"] = "deterministic"
    # ASR for the voice slice (app/asr/engine.py). "bhashini" = the gov
    # ULCA pipeline, with local Whisper as the fallback when Bhashini is
    # unreachable or rejects the keys (ASR_FALLBACK); "whisper" = local
    # only; "stub" echoes uploaded text files back as the transcript (tests).
    asr_engine: Literal["bhashini", "whisper", "stub"] = "bhashini"
    asr_fallback: bool = True
    asr_language: Literal["hi", "en", "pa"] = "hi"  # when the client sends none
    # Bhashini credentials from the Udyat (ULCA) profile page: the ULCA key
    # only looks up which model serves each language; the inference key
    # authorises the transcription call. Short names match the portal labels.
    bhashini_udyat_key: str = Field(
        "", validation_alias=AliasChoices("BHASHINI_UDYAT_KEY", "UDYAT_KEY"))
    bhashini_inference_key: str = Field(
        "", validation_alias=AliasChoices("BHASHINI_INFERENCE_KEY", "INFERENCE"))
    bhashini_pipeline_id: str = "64392f96daac500b55c543cd"  # MeitY pipeline
    bhashini_config_url: str = (
        "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline")
    bhashini_compute_url: str = (
        "https://dhruva-api.bhashini.gov.in/services/inference/pipeline")
    bhashini_timeout_s: float = 60
    whisper_model: str = "small"    # ~460 MB download, cached in DATA_DIR
    whisper_compute: str = "int8"   # CPU-friendly quantization
    # resolve an IPv4 address for the DB host at every connect (app/db.py).
    # On networks with a broken IPv6 path, libpq tries the AAAA record first
    # and stalls ~45 s per connection before falling back; forcing the A
    # record keeps connects at ~2 s. TLS still verifies the hostname.
    db_prefer_ipv4: bool = True
    # account-deletion requests (app/account.py) are emailed to the owner
    # through Resend's free tier (3,000 mails/month). Without a verified
    # domain Resend sends only from onboarding@resend.dev and only to the
    # address the Resend account was made with - which is exactly the
    # owner's inbox here. No key = requests are still stored and listed,
    # just not mailed; the sweep mails them once a key is set.
    resend_api_key: str = ""
    resend_url: str = "https://api.resend.com/emails"
    owner_email: str = ""
    mail_from: str = "Sehat Sathi <onboarding@resend.dev>"
    # local file storage root (uploads + rendered page images); swap to a
    # volume/object store at deploy time by pointing DATA_DIR elsewhere
    data_dir: Path = BACKEND_DIR / "data"

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL (psycopg3 driver) for the selected environment."""
        url = self.db_url if self.app_env == "prod" else (self.db_url_dev or self.db_url)
        if not url:
            raise RuntimeError(
                "no database URL configured - set DB_URL / DB_URL_DEV in "
                "backend/.env")
        return url.replace("postgresql://", "postgresql+psycopg://", 1)

    @property
    def auth_url(self) -> str:
        explicit = (self.neon_auth_url if self.app_env == "prod"
                    else self.neon_auth_url_dev)
        return (explicit or derive_auth_url(self.database_url)).rstrip("/")

    @property
    def auth_issuer(self) -> str:
        """Neon Auth sets iss AND aud to the auth host origin (no path)."""
        u = urlsplit(self.auth_url)
        return f"{u.scheme}://{u.netloc}"

    @property
    def auth_jwks_url(self) -> str:
        return f"{self.auth_url}/.well-known/jwks.json"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",")
                if o.strip()]

    @property
    def is_pooled(self) -> bool:
        """Neon's PgBouncer endpoints carry '-pooler' in the host; server-side
        prepared statements must be disabled on them."""
        return "-pooler" in self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
