"""API response models - the JSON shapes the frontend polls."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    page_index: int
    kind: str
    width: int | None
    height: int | None
    text_chars: int | None
    status: str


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


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_index: int
    kind: str
    name: str
    value: str | None
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    box: list[int]           # [x0,y0,x1,y1] contract space 0-1000
    confidence: float | None
    raw_text: str | None
    loinc_code: str | None   # empty until the normalization phase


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
