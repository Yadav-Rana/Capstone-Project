"""Anonymisation of a page image before it leaves the server (PLAN.md
section 11).

A scanned page carries the patient's name, age, sex, hospital ids, the
referring doctor, phone numbers and an address - none of which the
extraction engine needs (the prompt already tells it to ignore them) and
none of which should travel to a third party under the DPDP Act. So the
image the engine receives is a COPY with those lines painted over:

1. a local OCR pass (RapidOCR, CPU, no network) gives every printed line
   with its box;
2. lines that carry an identifier are found by rules - a label
   ("Patient", "Name :", "Age / Sex", "UHID", "Ref. by", "Mobile", ...),
   an honorific followed by a name ("Mr. ...", "Dr. ..."), or a value
   shape (a 10-digit phone number, an e-mail, an Aadhaar number);
3. a flagged line is masked together with everything printed to its
   RIGHT on the same row - the value usually sits in its own OCR box
   ("Patient's" | "RAJESH KUMAR"), and a two-column header row is all
   identifiers anyway;
4. the lab name and the report date are deliberately kept: the contract
   wants both (page.lab_name / page.report_date) and trends need the date.

What is NOT caught, and is said so on the consent screen: a name printed
with no label and no honorific, anything inside a barcode or QR code, and
handwriting the OCR cannot read. Masking is a best effort that removes the
common identifiers; it is not a guarantee.

Fail closed: if the OCR pass raises, the caller gets the exception and
must not send the original. A weak rule (address words, ward/bed, a lab
footer) never masks a line that looks like a lab result (number + unit),
so a test row can never disappear because its name contains "road" or
"bed"; the strong rules (patient / name label / honorific / ids / contact
values) always win.

The masked PNG is content-addressed by the ORIGINAL image's sha256
(<data_dir>/sent/<sha256>.png): the same page bytes always mask the same
way, so re-uploads, other users' copies and test re-runs never re-OCR.
"""

import asyncio
import hashlib
import io
import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from .config import get_settings

log = logging.getLogger(__name__)

VERSION = "redact-v1"
ENGINE = "rapidocr"
PAD = 4  # px painted around each masked box, so glyph edges never peek out

# A line that looks like a lab result: a number followed by a unit token.
# Weak rules must not mask these - a test row is the one thing we keep.
_RESULT_ROW = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:mg|gm|g|iu|u|ml|dl|l|mmol|meq|mcg|µg|ug|ng|pg|fl|"
    r"%|/cumm|/cu|/µl|/ul|cells|lakh|lakhs|million|x10|10\^|mm/hr|mm)\b",
    re.IGNORECASE)

# (reason, pattern, strong). Matched against the lower-cased, space-collapsed
# text of ONE OCR line. Word boundaries keep "age" out of "percentage" and
# "sex" out of "sex hormone binding globulin" (a real test).
_RULES: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    ("patient", re.compile(r"\bpatient(?!\s*(?:type|count|preparation))"), True),
    ("name", re.compile(r"(?:^|[|/])\s*(?:full\s*)?name\b|\bname\s*[:.\-]"), True),
    ("honorific", re.compile(
        r"\b(?:mr|mrs|ms|miss|master|baby|smt|shri|kumari|km|dr|prof)\.?\s+[a-z]{2,}"),
     True),
    ("age_sex", re.compile(
        r"\b(?:age|sex(?!\s*hormone)|gender|dob|d\.o\.b|date\s*of\s*birth|"
        r"birth\s*date|yrs?\b\s*/\s*[mf])\b"), True),
    ("id", re.compile(
        r"\b(?:uhid|umr|mrn|mr\.?\s*no|reg(?:n|istration)?\.?\s*(?:no|id|#)|"
        r"ip\s*no|op\s*no|opd\s*no|ipd\s*no|patient\s*id|pid|p\.?\s*id|"
        r"lab\s*(?:no|id|ref)|sample\s*(?:no|id)|specimen\s*(?:no|id)|"
        r"bill\s*(?:no|id)|\bbill\b|visit\s*(?:no|id)|episode|accession|"
        r"case\s*no|file\s*no|emp(?:loyee)?\s*(?:no|id)|id\s*(?:no|#|:)|"
        r"sid\s*[:#])"), True),
    ("referrer", re.compile(
        r"\b(?:ref(?:erred|erring|d)?\.?\s*(?:by|dr|doctor)|referred|referring|"
        r"consultant|physician|attending|collected\s*by|verified\s*by|"
        r"reported\s*by|checked\s*by|signature|technologist|pathologist)\b"),
     True),
    # "ph" alone is left out on purpose: urine pH is a real test row
    ("contact", re.compile(
        r"\b(?:mob|mobile|phone|tel|telephone|contact|e-?mail|whatsapp)\b|"
        r"\bph\.|\bph\s*no\b"), True),
    ("contact_value", re.compile(
        r"(?:\+?91[\s\-]*)?\b[6-9]\d{9}\b|\b\d{5}[\s\-]\d{5}\b|\S+@\S+\.\S+|"
        r"\b\d{4}\s\d{4}\s\d{4}\b"), True),
    ("identity_doc", re.compile(
        r"\b(?:aadhaar|aadhar|pan\s*(?:no|card)|passport|voter|insurance|"
        r"policy\s*no|tpa|employer)\b"), True),
    # weak: place words that also occur in lab headers and (rarely) in test
    # names, so they never beat a result row - see classify()
    ("address", re.compile(
        r"\b(?:address|addr|add\.|h\.?\s*no|house\s*no|street|road|nagar|"
        r"village|vill\.?|dist\.?|district|tehsil|pin\s*code|pincode|"
        r"pin\s*[:\-]?\s*\d{6})\b"), False),
    ("ward", re.compile(
        r"\b(?:ward|room|bed)\s*(?:no|/|:|\.)|\bward\s*/\s*room\b"), False),
)


@dataclass(frozen=True)
class Line:
    x0: int
    y0: int
    x1: int
    y1: int
    text: str
    score: float


@dataclass(frozen=True)
class Mask:
    box: tuple[int, int, int, int]   # pixel box on the page image
    reason: str
    text: str                        # what the OCR read there (audit only)


@dataclass(frozen=True)
class Redaction:
    png: bytes                       # the masked image - the ONLY bytes sent
    sent_sha256: str
    masks: tuple[Mask, ...]
    lines: int                       # OCR lines seen on the page
    seconds: float
    width: int
    height: int

    def audit(self) -> dict:
        """What the page row stores and the API shows: boxes in the same
        0-1000 contract space as item boxes, so the viewer can draw them."""
        def norm(b):
            x0, y0, x1, y1 = b
            return [round(x0 * 1000 / self.width), round(y0 * 1000 / self.height),
                    round(x1 * 1000 / self.width), round(y1 * 1000 / self.height)]
        return {
            "version": VERSION, "engine": ENGINE,
            "lines": self.lines, "seconds": round(self.seconds, 2),
            "sent_sha256": self.sent_sha256,
            "boxes": [{"box": norm(m.box), "reason": m.reason} for m in self.masks],
        }


# ------------------------------------------------------------------ OCR
_OCR_LOCK = threading.Lock()


@lru_cache
def _ocr():
    """One RapidOCR instance per process (about 2 s to load; the models
    ship inside the wheel, nothing is downloaded)."""
    from rapidocr import RapidOCR
    return RapidOCR()


def ocr_lines(image: Image.Image) -> list[Line]:
    import numpy as np
    arr = np.asarray(image.convert("RGB"))
    with _OCR_LOCK:  # the engine keeps per-call state; serialise it
        result = _ocr()(arr)
    if result.boxes is None:
        return []
    lines = []
    for box, text, score in zip(result.boxes, result.txts, result.scores):
        xs = [int(p[0]) for p in box]
        ys = [int(p[1]) for p in box]
        lines.append(Line(min(xs), min(ys), max(xs), max(ys),
                          str(text), float(score)))
    return lines


# ---------------------------------------------------------------- rules
def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def classify(text: str) -> str | None:
    """The reason a line is an identifier, or None. Pure, for tests."""
    t = _norm(text)
    if not t:
        return None
    looks_like_result = bool(_RESULT_ROW.search(t))
    for reason, pattern, strong in _RULES:
        if pattern.search(t) and (strong or not looks_like_result):
            return reason
    return None


def _same_row(a: Line, b: Line) -> bool:
    overlap = min(a.y1, b.y1) - max(a.y0, b.y0)
    return overlap > 0.5 * min(a.y1 - a.y0, b.y1 - b.y0)


def plan(lines: list[Line]) -> list[Mask]:
    """Which boxes to paint, and why. A flagged line takes every line to
    its right on the same row with it (the value of a label)."""
    masks: dict[int, Mask] = {}
    for i, line in enumerate(lines):
        reason = classify(line.text)
        if reason is None:
            continue
        masks.setdefault(i, Mask((line.x0, line.y0, line.x1, line.y1),
                                 reason, line.text))
        # the value of a BARE label ("Patient Name", "Ref. By :") is the
        # nearest box to its right; after that, and for a box that already
        # holds its value ("Mobile: 98..."), only continuations count - a
        # box starting with ":" or sitting right next to the previous one.
        # So "Address: ... | Report Date: ..." keeps its date, and a weak
        # word in a test name cannot take the result column with it.
        bare = reason not in ("honorific", "contact_value") \
            and not re.search(r"[:@\d]", line.text.rstrip(": "))
        right = sorted(((j, o) for j, o in enumerate(lines)
                        if j != i and o.x0 >= line.x0 and _same_row(line, o)),
                       key=lambda jo: jo[1].x0)
        prev = line
        for n, (j, other) in enumerate(right):
            gap = other.x0 - prev.x1
            height = min(prev.y1 - prev.y0, other.y1 - other.y0)
            adjacent = gap <= 1.5 * height
            continuation = other.text.lstrip().startswith((":", "-"))
            if not ((n == 0 and bare) or adjacent or continuation):
                break
            masks.setdefault(j, Mask((other.x0, other.y0, other.x1, other.y1),
                                     f"{reason}:row", other.text))
            prev = other
    return [masks[i] for i in sorted(masks)]


def paint(image: Image.Image, masks: list[Mask]) -> bytes:
    out = image.convert("RGB")
    draw = ImageDraw.Draw(out)
    for m in masks:
        x0, y0, x1, y1 = m.box
        draw.rectangle((max(0, x0 - PAD), max(0, y0 - PAD),
                        min(out.width, x1 + PAD), min(out.height, y1 + PAD)),
                       fill=(0, 0, 0))
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def redact_bytes(image_bytes: bytes) -> Redaction:
    """Blocking: OCR + rules + paint. Run in a worker thread."""
    t0 = time.perf_counter()
    with Image.open(io.BytesIO(image_bytes)) as im:
        im.load()
        lines = ocr_lines(im)
        masks = plan(lines)
        png = paint(im, masks)
        width, height = im.size
    return Redaction(png=png, sent_sha256=hashlib.sha256(png).hexdigest(),
                     masks=tuple(masks), lines=len(lines),
                     seconds=time.perf_counter() - t0,
                     width=width, height=height)


# ---------------------------------------------------------------- cache
def sent_path(image_sha256: str) -> Path:
    path = get_settings().data_dir / "sent" / f"{image_sha256}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _audit_path(image_sha256: str) -> Path:
    return sent_path(image_sha256).with_suffix(".json")


async def for_sending(image_path: Path, image_sha256: str | None
                      ) -> tuple[bytes, dict]:
    """The bytes allowed to leave the server for this page image, plus the
    audit dict for the page row. Cached by the original image's sha256;
    a cache hit is a file read, a miss is one OCR pass (about 6 s on CPU).
    Raises on any failure - the caller must then NOT fall back to the
    original bytes."""
    if image_sha256:
        cached, audit_file = sent_path(image_sha256), _audit_path(image_sha256)
        if cached.is_file() and audit_file.is_file():
            png, audit = await asyncio.gather(
                asyncio.to_thread(cached.read_bytes),
                asyncio.to_thread(audit_file.read_text, encoding="utf-8"))
            return png, json.loads(audit)
    original = await asyncio.to_thread(image_path.read_bytes)
    result = await asyncio.to_thread(redact_bytes, original)
    audit = result.audit()
    if image_sha256:
        def write():
            sent_path(image_sha256).write_bytes(result.png)
            _audit_path(image_sha256).write_text(json.dumps(audit),
                                                 encoding="utf-8")
        await asyncio.to_thread(write)
    log.info("redacted page image %s: %d of %d lines masked in %.1fs",
             image_sha256 or image_path.name, len(result.masks),
             result.lines, result.seconds)
    return result.png, audit
