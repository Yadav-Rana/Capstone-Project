"""API response models - the JSON shapes the frontend polls."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RedactedBox(BaseModel):
    box: list[int]   # [x0,y0,x1,y1] in 0-1000 of the page image, like item boxes
    reason: str      # patient / name / honorific / id / contact / ... (":row" = same-row value)


class RedactionOut(BaseModel):
    """What was painted over before this page's image left the server
    (app/redact.py). The masked PNG itself is GET .../image?sent=true."""
    version: str
    engine: str
    lines: int       # printed lines the OCR found on the page
    boxes: list[RedactedBox]
    seconds: float


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    page_index: int
    kind: str
    width: int | None
    height: int | None
    text_chars: int | None
    status: str
    redaction: RedactionOut | None = None   # null until first sent


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    mime_type: str
    byte_size: int
    sha256: str
    status: str
    page_count: int | None
    error: str | None
    created_at: datetime


class ReportDetail(ReportOut):
    pages: list[PageOut]


class ExtractQueued(BaseModel):
    report_id: uuid.UUID
    queued_pages: int


class CheckOut(BaseModel):
    """A value that cannot be real as it reads (app/plausibility.py):
    'impossible' carries the possible span in the test's canonical unit
    (null for a blood pressure pair that cannot be real as a pair);
    'range_reversed' means the printed range reads low above high."""
    problem: Literal["impossible", "range_reversed"]
    low: float | None = None
    high: float | None = None
    unit: str | None = None


class ReviewOut(BaseModel):
    """The user's verdict on one value plus its EFFECTIVE fields: the
    corrected ones after a correction, the extracted ones otherwise.
    `check` is the plausibility warning on those effective fields;
    `kept_unusual` says the user kept them as printed despite it."""
    status: Literal["unreviewed", "confirmed", "corrected", "rejected"]
    name: str | None = None
    value: str | None = None
    unit: str | None = None
    ref_low: str | None = None
    ref_high: str | None = None
    reviewed_at: datetime | None = None
    check: CheckOut | None = None
    kept_unusual: bool = False


class ReviewIn(BaseModel):
    """POST /reports/{id}/items/{item_id}/review. For 'corrected', only the
    fields sent replace the extracted ones; an empty string clears one."""
    action: Literal["confirmed", "corrected", "rejected", "reset"]
    name: str | None = Field(None, max_length=200)
    value: str | None = Field(None, max_length=64)
    unit: str | None = Field(None, max_length=64)
    ref_low: str | None = Field(None, max_length=64)
    ref_high: str | None = Field(None, max_length=64)
    # confirming or correcting to a value that cannot be real is refused
    # (422, detail.code "implausible") unless the user says to keep it
    keep_unusual: bool = False


class AddItemIn(BaseModel):
    """POST /reports/{id}/pages/{index}/items - a value the reader missed.
    It is saved as checked (the user typed it from the page)."""
    name: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=64)
    unit: str | None = Field(None, max_length=64)
    ref_low: str | None = Field(None, max_length=64)
    ref_high: str | None = Field(None, max_length=64)
    keep_unusual: bool = False   # same rule as a review: see ReviewIn


class ConfirmPageOut(BaseModel):
    confirmed: int           # values that were unreviewed and are now confirmed
    needs_look: int = 0      # unreviewed values left alone: they cannot be real as read


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_index: int
    kind: str
    name: str
    value: str | None
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    box: list[int] | None    # [x0,y0,x1,y1] contract space 0-1000; null = added by the user
    confidence: float | None
    raw_text: str | None
    loinc_code: str | None   # from the checked name (app/loinc.py); None = not grouped yet
    added_by_user: bool = False
    review: ReviewOut = Field(
        default_factory=lambda: ReviewOut(status="unreviewed"))


class PageItemsOut(BaseModel):
    """Items of ONE page from its newest valid extraction."""
    page_id: uuid.UUID
    page_index: int
    engine: str
    model_id: str
    prompt_version: str
    cached: bool             # served from cache-by-hash, no model call
    extracted_at: datetime
    items: list[ItemOut]


# -- trends (LOINC-grouped checked values) ------------------------------------

class TrendPointOut(BaseModel):
    at: datetime
    value: float             # in the series' canonical unit
    ref_low: float | None    # the printed range, converted alike
    ref_high: float | None
    report_id: uuid.UUID
    flag: Literal["in", "low", "high", "none"]


class TrendSeriesOut(BaseModel):
    code: str                # LOINC
    name: str
    category: str
    unit: str
    points: list[TrendPointOut]


class UnmappedOut(BaseModel):
    name: str
    count: int


class TrendsOut(BaseModel):
    series: list[TrendSeriesOut]
    unmapped: list[UnmappedOut]   # checked names not grouped yet
    unchecked: int                # values still waiting to be checked
    skipped_units: int            # left out: unit not known for that test
    skipped_unusual: int = 0      # left out: kept as printed, cannot be real
    mapping_version: str


Locale = Literal["en", "hi", "pa"]


# -- glossary & grounded explanations (app/glossary, app/explain) ------------

class GlossaryEntryOut(BaseModel):
    code: str                # LOINC
    category: str
    unit: str
    name: str
    what: str
    why: str
    high: str                # what a result ABOVE the printed range can go with
    low: str                 # ... BELOW
    affects: str
    sources: list[str]       # MedlinePlus pages the entry was written from


class GlossaryOut(BaseModel):
    version: str
    locale: Locale
    entries: list[GlossaryEntryOut]


class ExplanationResultOut(BaseModel):
    """The checked value against the range printed on ITS report - plain
    arithmetic, and the glossary paragraph that matches the outcome."""
    flag: Literal["in", "low", "high", "none"]
    value: str | None
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    meaning: str | None      # entry.high / entry.low, None when in range or no range


class ExplanationOut(BaseModel):
    """GET /reports/{id}/items/{item_id}/explanation. `result` is None
    until the value is confirmed or corrected: the test description is
    always available, the interpretation only for checked values."""
    code: str
    checked: bool
    version: str
    entry: GlossaryEntryOut
    result: ExplanationResultOut | None = None


# -- user preferences ---------------------------------------------------------


class PreferencesIn(BaseModel):
    locale: Locale


class ConsentOut(BaseModel):
    """The user's answer to the consent notice (app/consent.py). The screen
    is due whenever `version` differs from `current` - never asked, or the
    notice changed since. `given` is the answer at that version."""
    version: str | None      # notice version answered; null = never asked
    given: bool              # false when unanswered, declined or outdated
    current: str             # the version the server requires today
    answered_at: datetime | None = None


class ConsentIn(BaseModel):
    version: str             # must be the current version (409 otherwise)
    given: bool


DeletionReason = Literal["privacy", "not_useful", "hard_to_use", "other_app",
                         "other"]


class DeletionRequestIn(BaseModel):
    reason: DeletionReason
    note: str | None = Field(None, max_length=1000)


class DeletionRequestOut(BaseModel):
    """The account's open deletion request (app/account.py). The erasure
    is done by hand; `email` is where the owner will reply."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reason: DeletionReason
    note: str | None
    email: str | None
    status: str
    created_at: datetime


class PreferencesOut(BaseModel):
    locale: Locale | None = None   # null = not chosen yet (first login)
    consent: ConsentOut


# -- prediction & precaution layer (PLAN.md section 7) -----------------------

class ProfileIn(BaseModel):
    """Health-profile upsert. Everything optional - the engine reports
    missing inputs per card instead of forcing a complete form."""
    birth_year: int | None = Field(None, ge=1900, le=2030)
    sex: Literal["male", "female"] | None = None
    height_cm: float | None = Field(None, gt=50, lt=260)
    weight_kg: float | None = Field(None, gt=10, lt=400)
    waist_cm: float | None = Field(None, gt=30, lt=250)
    smoker: bool | None = None
    diabetes: bool | None = None
    bp_medication: bool | None = None
    high_glucose_history: bool | None = None
    physical_activity: bool | None = None
    vegetables_daily: bool | None = None
    family_diabetes: Literal["none", "second_degree", "first_degree"] | None = None


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime | None = None


class PredictionOut(BaseModel):
    """One precaution card. Bands only - the raw score/probability stays
    in the audit row and is never serialized here."""
    condition: str           # blood_sugar | heart | blood_pressure
    status: str              # computed | insufficient | not_applicable
    band: str | None         # no_action | watch | discuss
    model_id: str
    model_version: str
    drivers: list[dict]      # {name, value, ...} rows the card shows
    missing: list[str]       # machine keys the frontend maps to strings
    computed_at: datetime


class VitalIn(BaseModel):
    kind: Literal["bp", "glucose", "weight", "pulse"]
    value: float = Field(gt=0)
    value2: float | None = Field(None, gt=0)  # BP diastolic
    unit: str | None = None
    source: Literal["manual", "voice"] = "manual"
    note: str | None = None                   # voice: the transcript
    measured_at: datetime | None = None       # default: now


class VitalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    value: float
    value2: float | None
    unit: str | None
    source: str
    note: str | None
    measured_at: datetime


class VoiceCandidate(BaseModel):
    kind: str
    value: float
    value2: float | None
    unit: str
    matched: str             # transcript fragment, shown for confirmation
    check: CheckOut | None = None   # cannot be real - POST /vitals would refuse it


class VoiceParseOut(BaseModel):
    """POST /vitals/voice result: nothing is saved yet - the user confirms
    each candidate through POST /vitals."""
    transcript: str
    language: str
    engine: str
    model_id: str
    candidates: list[VoiceCandidate]
