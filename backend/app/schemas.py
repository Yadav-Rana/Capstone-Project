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
