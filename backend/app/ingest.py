"""Report ingestion: uploaded file -> page rows (PROJECT_OVERVIEW section 4a).

Per page:
- text-layer probe via PyMuPDF: >= TEXT_LAYER_MIN_CHARS -> digital, else
  scanned. Digital pages get their text stored (pdfplumber, the tool the
  plan names for digital extraction) and NEVER cost a model call.
- scanned pages are rendered to PNG at RENDER_DPI (A4 @ 200 DPI is about
  1654x2339 px - the exact page class the vlm benchmark validated engines
  on) and hashed: image_sha256 is the cache key the extraction step will
  dedupe on before spending any model request.

Image uploads (jpg/png) are a single scanned page; the upload itself serves
as the page image, re-encoded to PNG only for a uniform on-disk format.

The blocking work (PyMuPDF/pdfplumber/PIL) runs in a worker thread via
asyncio.to_thread; only the DB writes touch the event loop.
"""

import asyncio
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
import pymupdf
from PIL import Image

from .config import get_settings
from .db import SessionLocal
from .models import Page, Report
from .storage import page_image_path

TEXT_LAYER_MIN_CHARS = 50
RENDER_DPI = 200


@dataclass
class PageResult:
    index: int
    kind: str  # digital | scanned
    width: int | None
    height: int | None
    text: str | None
    text_chars: int
    image_sha256: str | None


def _ingest_image(data: bytes, report_id: str) -> list[PageResult]:
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        width, height = im.size
        out = io.BytesIO()
        im.save(out, format="PNG")
    png = out.getvalue()
    page_image_path(report_id, 0).write_bytes(png)
    return [PageResult(index=0, kind="scanned", width=width, height=height,
                       text=None, text_chars=0,
                       image_sha256=hashlib.sha256(png).hexdigest())]


def _ingest_pdf(data: bytes, report_id: str) -> list[PageResult]:
    results: list[PageResult] = []
    plumber = None
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for i, page in enumerate(doc):
                chars = len(page.get_text().strip())
                if chars >= TEXT_LAYER_MIN_CHARS:
                    if plumber is None:
                        plumber = pdfplumber.open(io.BytesIO(data))
                    text = plumber.pages[i].extract_text() or ""
                    results.append(PageResult(
                        index=i, kind="digital", width=None, height=None,
                        text=text, text_chars=chars, image_sha256=None))
                else:
                    pix = page.get_pixmap(dpi=RENDER_DPI)
                    png = pix.tobytes("png")
                    page_image_path(report_id, i).write_bytes(png)
                    results.append(PageResult(
                        index=i, kind="scanned",
                        width=pix.width, height=pix.height,
                        text=None, text_chars=chars,
                        image_sha256=hashlib.sha256(png).hexdigest()))
    finally:
        if plumber is not None:
            plumber.close()
    return results


def process_document(upload_path: Path, mime_type: str,
                     report_id: str) -> list[PageResult]:
    data = upload_path.read_bytes()
    if mime_type == "application/pdf":
        return _ingest_pdf(data, report_id)
    return _ingest_image(data, report_id)


async def ingest_report(report_id, upload_path: Path, mime_type: str) -> None:
    """Background task: runs after the upload response is sent. Owns its own
    session - the request's session is long gone by the time this runs."""
    async with SessionLocal() as session:
        report = await session.get(Report, report_id)
        if report is None:
            return
        report.status = "processing"
        await session.commit()
        try:
            pages = await asyncio.to_thread(
                process_document, upload_path, mime_type, str(report_id))
            for p in pages:
                session.add(Page(
                    report_id=report_id, page_index=p.index, kind=p.kind,
                    width=p.width, height=p.height, text=p.text,
                    text_chars=p.text_chars, image_sha256=p.image_sha256,
                    # digital pages are complete here; scanned ones wait for
                    # the extraction step (VLMClient slice)
                    status="extracted" if p.kind == "digital" else "pending",
                ))
            report.page_count = len(pages)
            report.status = "done"
            report.error = None
        except Exception as e:  # a bad file must mark the report, not crash the app
            report.status = "failed"
            report.error = f"{type(e).__name__}: {e}"[:2000]
        await session.commit()
        done = report.status == "done"

    # AUTO_EXTRACT chains extraction straight after ingestion (opt-in - the
    # default stays manual so test uploads don't burn the 20/day quota).
    # Imported here: ingest -> extract only on this path, no import cycle.
    if done and get_settings().auto_extract:
        from .extract import extract_report
        await extract_report(report_id)
