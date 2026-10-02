"""Application tables (public schema), designed against the extraction
contract (vlm/contract/schema.json): the DB stores what the contract
guarantees, never any engine-specific shape - that is the whole point of the
contract (vlm/PLAN.md section 1).

Users are NOT modeled here. Neon Auth owns identity in its managed
neon_auth schema (user/session/account/jwks tables, provisioned 2026-08-15).
App rows carry user_id as indexed text matching neon_auth."user".id -
deliberately NO cross-schema foreign key, so Neon's managed migrations can
never deadlock or cascade into ours (their recommended pattern).

Cache-by-hash design (PROJECT_OVERVIEW section 4b - critical at 20 requests/
day/model): pages carry image_sha256; before any engine call, look up an
existing valid extraction for (image_sha256, engine, prompt_version) via
pages JOIN extractions - a re-uploaded report costs zero model requests.

Extraction lineage is append-only: a page can hold many extractions (one per
engine/prompt/re-run); extracted_items rows belong to ONE extraction, and
the newest valid extraction wins at read time. Nothing is overwritten -
that is both the audit story (thesis) and what makes re-running engines safe.
"""

import uuid
from datetime import date, datetime

# sqlalchemy's text() is aliased: Page.text (the column) would shadow it
# inside class bodies otherwise.
from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime,
                        Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, func)
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin


class Report(TimestampMixin, Base):
    """One uploaded document (PDF or single image)."""
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    user_id: Mapped[str] = mapped_column(String(64), index=True)  # neon_auth."user".id
    filename: Mapped[str] = mapped_column(String(512))
    mime_type: Mapped[str] = mapped_column(String(128))
    byte_size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(
        String(16), server_default=sql("'uploaded'"))
    page_count: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    # soft delete: DELETE /reports/{id} only sets this; every read filters
    # it out, and every row and file stays
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, server_default=sql("false"), nullable=False)

    pages: Mapped[list["Page"]] = relationship(
        back_populates="report", cascade="all, delete-orphan")

    __table_args__ = (
        # same user re-uploading the same bytes = the same LIVE report row;
        # a deleted report does not block uploading the file again
        Index("uq_reports_user_id_sha256_live", "user_id", "sha256",
              unique=True, postgresql_where=sql("not is_deleted")),
        CheckConstraint(
            "status in ('uploaded','processing','done','failed')",
            name="status"),
    )


class Page(TimestampMixin, Base):
    """One page of a report - the unit of extraction (one page = one model
    request, PROJECT_OVERVIEW section 4a)."""
    __tablename__ = "pages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    page_index: Mapped[int] = mapped_column(Integer)  # 0-based
    kind: Mapped[str] = mapped_column(String(8))      # digital | scanned
    width: Mapped[int | None] = mapped_column(Integer)   # rendered image px
    height: Mapped[int | None] = mapped_column(Integer)
    image_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    text_chars: Mapped[int | None] = mapped_column(Integer)  # text-layer probe
    text: Mapped[str | None] = mapped_column(Text)  # digital pages: extracted text layer
    status: Mapped[str] = mapped_column(
        String(16), server_default=sql("'pending'"))
    # what was painted over before the image left the server (app/redact.py
    # audit: version, boxes in 0-1000 space with reasons, sent_sha256).
    # Null until the page is first sent; digital pages never are.
    redaction: Mapped[dict | None] = mapped_column(JSONB)

    report: Mapped[Report] = relationship(back_populates="pages")
    extractions: Mapped[list["Extraction"]] = relationship(
        back_populates="page", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("report_id", "page_index"),
        CheckConstraint("kind in ('digital','scanned')", name="kind"),
        CheckConstraint(
            "status in ('pending','extracting','extracted','failed')",
            name="status"),
    )


class Extraction(TimestampMixin, Base):
    """One engine run over one page. Append-only: re-runs and other engines
    add rows; the newest valid one wins at read time."""
    __tablename__ = "extractions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"))
    engine: Mapped[str] = mapped_column(String(32))    # gemini | local-3b | kaggle-7b | pdfplumber
    model_id: Mapped[str] = mapped_column(String(128))  # e.g. gemini-3.7-flash
    prompt_version: Mapped[str] = mapped_column(String(8))    # v1 | v2 | ...
    contract_version: Mapped[str] = mapped_column(String(8))  # from payload
    is_valid: Mapped[bool] = mapped_column(Boolean)
    seconds: Mapped[float | None] = mapped_column(Float)
    payload: Mapped[dict] = mapped_column(JSONB)  # full contract JSON, boxes in 0-1000
    contract_errors: Mapped[list | None] = mapped_column(JSONB)
    box_audit: Mapped[dict | None] = mapped_column(JSONB)
    # cache-by-hash lineage: set when this row was copied from another page's
    # extraction (same image_sha256/engine/prompt) instead of a model call
    cached_from: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("extractions.id", ondelete="SET NULL"))

    page: Mapped[Page] = relationship(back_populates="extractions")
    items: Mapped[list["ExtractedItem"]] = relationship(
        back_populates="extraction", cascade="all, delete-orphan")

    __table_args__ = (
        # the cache-by-hash lookup path
        Index("ix_extractions_cache", "page_id", "engine", "prompt_version"),
    )


class ExtractedItem(Base):
    """One contract item, flattened for querying (trends, per-test history).
    Values stay TEXT exactly as printed - the transcribe-never-normalize
    contract rule; numeric casting is a read-time concern. loinc_code is the
    normalization phase's slot, empty until then."""
    __tablename__ = "extracted_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    extraction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extractions.id", ondelete="CASCADE"))
    item_index: Mapped[int] = mapped_column(Integer)  # order within payload
    kind: Mapped[str] = mapped_column(String(16))     # lab_test | medication | vital | note
    name: Mapped[str] = mapped_column(Text)
    value: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(64))
    ref_low: Mapped[str | None] = mapped_column(String(64))
    ref_high: Mapped[str | None] = mapped_column(String(64))
    # [x0,y0,x1,y1] contract 0-1000; null only for a value the user added
    box: Mapped[list | None] = mapped_column(JSONB)
    confidence: Mapped[float | None] = mapped_column(Float)
    raw_text: Mapped[str | None] = mapped_column(Text)
    loinc_code: Mapped[str | None] = mapped_column(String(16), index=True)
    # a value the reader missed, typed in by the user (POST .../items): it
    # sits beside the read values of the same extraction, never in its
    # payload, so cache-by-hash copies can never carry it to another user
    added_by_user: Mapped[bool] = mapped_column(
        Boolean, server_default=sql("false"), nullable=False)

    extraction: Mapped[Extraction] = relationship(back_populates="items")

    __table_args__ = (
        UniqueConstraint("extraction_id", "item_index"),
        CheckConstraint(
            "kind in ('lab_test','medication','vital','note')", name="kind"),
    )


class ItemReview(Base):
    """One user decision on one extracted value - the verify-and-correct
    loop (PROJECT_OVERVIEW section 3, contribution 2). Append-only like the
    extraction lineage it sits on: the extracted_items row is never edited;
    every decision is a new row carrying the full field snapshot (for a
    correction, the corrected fields), and the newest review per item wins
    at read time. 'reset' puts an item back to unreviewed. Downstream
    consumers (predictions today, trends next) read ONLY confirmed or
    corrected values."""
    __tablename__ = "item_reviews"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extracted_items.id", ondelete="CASCADE"))
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(16))
    name: Mapped[str | None] = mapped_column(Text)
    value: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(64))
    ref_low: Mapped[str | None] = mapped_column(String(64))
    ref_high: Mapped[str | None] = mapped_column(String(64))
    # the user kept a value that cannot be real as printed, past the
    # plausibility warning (app/plausibility.py) - audit of the override
    kept_unusual: Mapped[bool] = mapped_column(
        Boolean, server_default=sql("false"), nullable=False)
    # clock_timestamp, not now(): now() is the transaction start, so two
    # decisions in one transaction would tie on "newest wins"
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()"),
        nullable=False)

    __table_args__ = (
        Index("ix_item_reviews_read", "item_id", "created_at"),
        CheckConstraint(
            "action in ('confirmed','corrected','rejected','reset')",
            name="action"),
    )


class HealthProfile(TimestampMixin, Base):
    """One optional questionnaire row per user - the profile inputs the
    prediction layer needs (FINDRISC items, WHO CVD covariates). Every
    field is nullable: the engine reports what is missing instead of
    guessing, and cards stay honest about their inputs."""
    __tablename__ = "health_profiles"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    birth_year: Mapped[int | None] = mapped_column(Integer)
    sex: Mapped[str | None] = mapped_column(String(8))       # male | female
    height_cm: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    waist_cm: Mapped[float | None] = mapped_column(Float)
    smoker: Mapped[bool | None] = mapped_column(Boolean)
    diabetes: Mapped[bool | None] = mapped_column(Boolean)   # diagnosed
    bp_medication: Mapped[bool | None] = mapped_column(Boolean)
    high_glucose_history: Mapped[bool | None] = mapped_column(Boolean)
    physical_activity: Mapped[bool | None] = mapped_column(Boolean)  # >=30 min/day
    vegetables_daily: Mapped[bool | None] = mapped_column(Boolean)
    # none | second_degree | first_degree (FINDRISC family-history item)
    family_diabetes: Mapped[str | None] = mapped_column(String(16))

    __table_args__ = (
        CheckConstraint("sex in ('male','female')", name="sex"),
        CheckConstraint(
            "family_diabetes in ('none','second_degree','first_degree')",
            name="family_diabetes"),
    )


class VitalLog(TimestampMixin, Base):
    """One user-logged vital (manual form or the voice slice). BP uses
    value/value2 as systolic/diastolic; everything else uses value alone."""
    __tablename__ = "vitals_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # bp | glucose | weight | pulse
    value: Mapped[float] = mapped_column(Float)
    value2: Mapped[float | None] = mapped_column(Float)  # BP diastolic
    unit: Mapped[str | None] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(8))       # manual | voice
    note: Mapped[str | None] = mapped_column(Text)       # voice: the transcript
    measured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("kind in ('bp','glucose','weight','pulse')",
                        name="kind"),
        CheckConstraint("source in ('manual','voice')", name="source"),
    )


class RiskAssessment(TimestampMixin, Base):
    """One precaution the engine computed - append-only, like extraction
    lineage: every band ever shown is auditable with the exact inputs and
    model version that produced it. New rows are added only when the
    inputs or band changed; the newest row per condition wins at read
    time (PLAN.md section 7)."""
    __tablename__ = "risk_assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    condition: Mapped[str] = mapped_column(String(32))  # blood_sugar | heart | blood_pressure
    engine: Mapped[str] = mapped_column(String(32))     # deterministic | learned
    model_id: Mapped[str] = mapped_column(String(64))   # findrisc | who-cvd-2019-lab | ...
    model_version: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))     # computed | insufficient | not_applicable
    band: Mapped[str | None] = mapped_column(String(16))  # no_action | watch | discuss
    inputs: Mapped[dict] = mapped_column(JSONB)         # exact input snapshot
    detail: Mapped[dict | None] = mapped_column(JSONB)  # scores, trend, drivers

    __table_args__ = (
        Index("ix_risk_assessments_read", "user_id", "condition",
              "created_at"),
        CheckConstraint(
            "band is null or band in ('no_action','watch','discuss')",
            name="band"),
    )


class UserPreference(TimestampMixin, Base):
    """Settings that follow the account across devices: the interface
    language, picked on the first screen after login (a null locale means
    "not chosen yet", which is what shows that screen), and the answer to
    the consent notice (app/consent.py). consent_version is the notice
    version the user answered - null means never asked; a version older
    than the current one means the screen comes back. consent_given is
    the answer itself, so "no" is remembered and not re-asked."""
    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    locale: Mapped[str | None] = mapped_column(String(8))
    consent_version: Mapped[str | None] = mapped_column(String(32))
    consent_given: Mapped[bool | None] = mapped_column(Boolean)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("locale in ('en','hi','pa')", name="locale"),
    )


class DeletionRequest(TimestampMixin, Base):
    """A user asking for their whole account to be erased (app/account.py).
    The app never erases on its own: the request is the record, the owner
    is emailed, and the erasure itself is done by hand. One open request
    per account (partial unique index). email is the account's address
    when it was made, so the owner can still reply after the erasure.
    notified_status is what the owner was last told ("open", then
    "withdrawn" if the user changes their mind); the sweep resends while
    it lags behind status."""
    __tablename__ = "deletion_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=sql("gen_random_uuid()"))
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(16), server_default=sql("'open'"), nullable=False)
    notified_status: Mapped[str | None] = mapped_column(String(16))
    notify_attempts: Mapped[int] = mapped_column(
        Integer, server_default=sql("0"), nullable=False)
    notify_error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index("uq_deletion_requests_open", "user_id", unique=True,
              postgresql_where=sql("status = 'open'")),
        CheckConstraint("status in ('open','withdrawn','done')",
                        name="status"),
        CheckConstraint(
            "reason in ('privacy','not_useful','hard_to_use','other_app',"
            "'other')", name="reason"),
    )


class QuotaLedger(Base):
    """Daily request counter per provider model - the 20-requests/day/model
    Gemini free tier makes this load-bearing, not bookkeeping. quota_date is
    the PACIFIC calendar day (Gemini resets midnight Pacific)."""
    __tablename__ = "quota_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(32))   # gemini | groq | ...
    model: Mapped[str] = mapped_column(String(64))
    quota_date: Mapped[date] = mapped_column(Date)
    requests_used: Mapped[int] = mapped_column(
        Integer, server_default=sql("0"))

    __table_args__ = (
        UniqueConstraint("provider", "model", "quota_date"),
    )
