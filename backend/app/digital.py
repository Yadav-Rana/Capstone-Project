"""Digital-page text layer -> contract items, at zero model cost.

PROJECT_OVERVIEW section 4a/4b: a page with a real text layer never costs a
model request - pdfplumber gives the exact printed text with character
positions, so boxes are real, not estimated. This module is the "pdftext"
engine in the extraction lineage (extractions.engine = "pdftext",
prompt_version = PARSER_VERSION): same contract, same validate(), same
append-only rows, so the frontend never learns which engine produced a page.

Parsing is deliberately precision-first (v1):
- a line is scanned for "row tails":
      <value> [flag] [unit] [reference range]
  with finditer, so a two-column layout ("Hb 13.2 g/dL 13-17  RBC 4.5 ...")
  yields one row per tail and the name is the text between tails;
- a tail only counts as a row when it carries a whitelisted unit OR a
  reference range. Bare "<words> <number>" lines (Age : 45 Years, Page 1 of
  2, Reg No 12345, dates, phone numbers) are metadata, not results;
- ref-only rows (no unit) additionally require the value to sit within
  [low/10, high*10] - the phone-number / id-number guard;
- values stay strings exactly as printed ("< 5", "08", "1,50,000"); flags
  (H/L/*) go to raw_text, never into value (contract rule);
- qualitative results (Negative/Reactive/1:80 titres) and names wrapped onto
  a separate line are NOT parsed in v1 - known recall limits, recorded in
  the page warnings, never a wrong item.

Bump PARSER_VERSION whenever these rules change: extract_report() re-parses
digital pages lacking a valid pdftext extraction at the current version, so
an upgrade is one POST /extract away and the old rows stay as lineage.
"""

import re
from dataclasses import dataclass

import pdfplumber

from .vlm.contract import CONTRACT_VERSION, normalize_boxes

ENGINE_NAME = "pdftext"
PARSER_VERSION = "v1"
MODEL_ID = f"pdfplumber-{pdfplumber.__version__}"

# ----------------------------------------------------------------- grammar
NUM = r"\d+(?:,\d+)*(?:\.\d+)?"
FLAG = r"(?:\*+|[HL]{1,2}|↑|↓)"
# Units seen across the bench ground truth + common Indian lab formats. Each
# alternative must be followed by a boundary (see _UNIT_END), so the regex
# engine backtracks past short alternatives ("mm") into longer ones
# ("mm/hr") - ordering inside the alternation does not matter.
_MICRO = "(?:µ|μ|u|mc)"
_UNITS = [
    r"gm?\s?%", r"gm?\s?/\s?d?[lL]", r"g/[lL]",
    r"mg\s?/\s?d?[lL]", r"mg/24\s?hrs?", r"mg/g", r"mg/m?mol",
    _MICRO + r"g\s?/\s?d?[lL]", r"ng\s?/\s?m?[lL]", r"ng/d[lL]",
    r"pg\s?/\s?m[lL]", r"pg", r"f[lL]", r"%",
    r"(?:cells|thou(?:sand)?|lakhs?|lacs?|mill(?:ion)?|K|M)?\s?/\s?"
    r"(?:cu\.?\s?mm|cumm|c\.?mm|mm\s?3|mm³|" + _MICRO + r"[lL]|[lL])",
    r"(?:x|×)\s?10\s?\^?\s?\d+\s?/\s?(?:" + _MICRO + r"[lL]|[lL]|cumm|cu\.?\s?mm)",
    r"10\^\d+\s?/\s?" + _MICRO + r"?[lL]",
    r"m?IU\s?/\s?m?[lL]", _MICRO + r"IU\s?/\s?m[lL]", r"I?U\s?/\s?[lL]",
    r"U\s?/\s?m[lL]", r"KU/[lL]", r"m?Eq\s?/\s?[lL]",
    r"(?:m|n|p|" + _MICRO + r")?mol\s?/\s?[lL]", r"mOsm/kg",
    r"mm(?:\s?/\s?(?:1st\s?)?hr)?", r"mm\s?Hg", r"sec(?:onds|s)?",
    r"min(?:utes|s)?", r"ratio", r"bpm", r"kg", r"cm", r"°\s?[CF]",
    r"%\s?of\s?total",
]
_UNIT_END = r"(?=[\s)\]]|$)"
UNIT = r"(?:" + "|".join(_UNITS) + r")" + _UNIT_END
_RANGE = rf"(?P<low>{NUM})\s*(?:-|–|—|−|to)\s*(?P<high>{NUM})"
_HIGH_ONLY = (r"(?:[<≤]\s*=?|up\s?to|upto|below|less\s+than|max(?:imum)?\.?)"
              rf"\s*(?P<high2>{NUM})")
_LOW_ONLY = (r"(?:[>≥]\s*=?|above|more\s+than|min(?:imum)?\.?|over)"
             rf"\s*(?P<low2>{NUM})")
REF = rf"(?:{_RANGE}|{_HIGH_ONLY}|{_LOW_ONLY})"

ROW_TAIL = re.compile(
    rf"(?<![\w.,/:-])(?P<value>[<>]?\s?{NUM})"
    rf"(?:\s?(?P<flag>{FLAG})(?=\s|$))?"
    rf"(?:\s*(?P<unit>{UNIT}))?"
    rf"(?:\s*(?P<flag2>{FLAG})(?=\s|$))?"
    rf"(?:\s*[\(\[]?\s*(?P<ref>{REF})(?:\s*{UNIT})?\s*[\)\]]?)?"
    rf"(?=\s|$)",
    re.IGNORECASE)

# "<key> <number>" lines that are never results even with a unit-like token
META_NAME = re.compile(
    r"^(?:age|dob|date|reported?|collected?|received?|printed|registered|"
    r"reg(?:\.|istration|n)?\s*no|patient\s*(?:id|no)|ref(?:erred|\.)?\s*by|"
    r"tel|ph(?:one)?|mob(?:ile)?|pin(?:code)?|page|sample\s*(?:id|no)|"
    r"lab\s*(?:id|no)|bill\s*no|uhid|mrn|sr\.?\s*no|s\.?\s*no)\b",
    re.IGNORECASE)
LAB_NAME_HINT = re.compile(
    r"lab|diagnos|patholog|hospital|clinic|health|medical|centre|center",
    re.IGNORECASE)
DATE = re.compile(
    r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
    r"\d{1,2}(?:st|nd|rd|th)?[\s-]*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|"
    r"nov|dec)[a-z]*[\s,-]*\d{2,4}",
    re.IGNORECASE)
REPORT_DATE_HINT = re.compile(r"report", re.IGNORECASE)
ANY_DATE_HINT = re.compile(r"date|dated|on\s*:", re.IGNORECASE)

NO_ITEMS_WARNING = "no_items_recognized"
LIMITS_WARNING = "pdftext_v1_skips_qualitative_and_wrapped_rows"


@dataclass
class Line:
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    chars: list          # pdfplumber char dicts, in reading order


@dataclass
class Row:
    name: str
    value: str
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    start: int           # span within the line text: name start
    end: int             # ... tail end
    confidence: float


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_line(text: str) -> list[Row]:
    """All result rows on one printed line (0, 1, or several for
    multi-column layouts). Pure text rules - see the module docstring."""
    rows: list[Row] = []
    prev_end = 0
    for m in ROW_TAIL.finditer(text):
        unit = m.group("unit")
        ref = m.group("ref")
        if not unit and not ref:
            continue                       # bare number: not a result tail
        name = text[prev_end:m.start()].strip(" \t:;-–—.")
        if not name or not any(c.isalpha() for c in name):
            continue
        if META_NAME.match(name):
            prev_end = m.end()
            continue
        low = m.group("low") or m.group("low2")
        high = m.group("high") or m.group("high2")
        value = m.group("value").strip()
        if ref and not unit:
            v = _num(re.sub(r"[<>\s]", "", value))
            lo = _num(low) if low else None
            hi = _num(high) if high else None
            if (lo is not None and v < lo / 10) or (hi is not None and v > hi * 10):
                continue                   # id/phone number, not a result
            if lo is not None and hi is not None and lo > hi:
                continue
        confidence = 0.95 if (unit and ref) else 0.85 if unit else 0.75
        rows.append(Row(name=name, value=value,
                        unit=unit.strip() if unit else None,
                        ref_low=low, ref_high=high,
                        start=prev_end, end=m.end(), confidence=confidence))
        prev_end = m.end()
    return rows


def _span_box(line: "Line", start: int, end: int) -> tuple[float, float, float, float]:
    """Bounding box of line.text[start:end] from the char positions. The
    line text is regenerated from the chars (spaces may be synthetic), so
    walk both in step and fall back to the whole line on any mismatch."""
    chars = [c for c in line.chars if not c["text"].isspace()]
    xs: list[tuple[float, float]] = []
    ci = 0
    try:
        for ti, t in enumerate(line.text):
            if t.isspace():
                continue
            if chars[ci]["text"] != t:
                # a multi-char glyph (ligature) or a decomposed char: give up
                raise ValueError(t)
            if start <= ti < end:
                xs.append((chars[ci]["x0"], chars[ci]["x1"]))
            ci += 1
    except (IndexError, ValueError):
        return line.x0, line.top, line.x1, line.bottom
    if not xs:
        return line.x0, line.top, line.x1, line.bottom
    return min(x for x, _ in xs), line.top, max(x for _, x in xs), line.bottom


def _header(lines: list["Line"]) -> tuple[str | None, str | None]:
    lab_name = next((l.text.strip() for l in lines[:6]
                     if LAB_NAME_HINT.search(l.text) and not DATE.search(l.text)
                     and not parse_line(l.text)), None)
    report_date = None
    for hint in (REPORT_DATE_HINT, ANY_DATE_HINT):
        for l in lines[:40]:
            if hint.search(l.text):
                d = DATE.search(l.text)
                if d:
                    report_date = d.group(0)
                    break
        if report_date:
            break
    return lab_name, report_date


def parse_lines(lines: list["Line"], page_index: int,
                width: float, height: float) -> dict:
    """Contract document for one digital page (boxes in contract space) plus
    two side values the persister pops before validation: `_box_audit` and
    `_raw` (the line texts, written as the page's evidence file). page_index
    is 0-based; width/height are the page size in PDF points."""
    items = []
    for line in lines:
        for row in parse_line(line.text):
            x0, y0, x1, y1 = _span_box(line, row.start, row.end)
            items.append({
                "kind": "lab_test", "name": row.name, "value": row.value,
                "unit": row.unit, "ref_low": row.ref_low,
                "ref_high": row.ref_high,
                # tenths of a point, as ints, for normalize_boxes
                "box": [round(x0 * 10), round(y0 * 10),
                        round(x1 * 10), round(y1 * 10)],
                "confidence": row.confidence, "raw_text": line.text.strip(),
            })
    lab_name, report_date = _header(lines)
    doc = {
        "contract_version": CONTRACT_VERSION,
        "page": {"index": page_index + 1, "source": "digital",
                 "lab_name": lab_name, "report_date": report_date},
        "items": items,
        "item_count_claimed": len(items),
        "warnings": [LIMITS_WARNING] + ([NO_ITEMS_WARNING] if not items else []),
    }
    audit = normalize_boxes(doc, max(1, round(width * 10)),
                            max(1, round(height * 10)))
    for item in items:                       # a thin line must still be a box
        b = item["box"]
        if b[2] <= b[0]:
            b[0], b[2] = (999, 1000) if b[0] >= 1000 else (b[0], b[0] + 1)
        if b[3] <= b[1]:
            b[1], b[3] = (999, 1000) if b[1] >= 1000 else (b[1], b[1] + 1)
    doc["_box_audit"] = audit
    doc["_raw"] = "\n".join(l.text for l in lines)   # evidence, like .raw.txt
    return doc


def page_lines(page) -> list["Line"]:
    """pdfplumber text lines with their chars - the parser's input. Blocking
    (call from a worker thread)."""
    out = []
    for l in page.extract_text_lines(return_chars=True, strip=True):
        if l["text"].strip():
            out.append(Line(text=l["text"], x0=l["x0"], top=l["top"],
                            x1=l["x1"], bottom=l["bottom"], chars=l["chars"]))
    return out


def parse_page(page, page_index: int) -> dict:
    """Contract doc for one pdfplumber page (0-based page_index)."""
    return parse_lines(page_lines(page), page_index,
                       float(page.width), float(page.height))
