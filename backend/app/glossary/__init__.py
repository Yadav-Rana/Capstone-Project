"""Vetted plain-language glossary: one entry per LOINC-coded test, per language.

PROJECT_OVERVIEW section 4 ("explanation engine ... grounded in vetted
glossary, never free generation") and section 5 ("nothing is explained
until the user verifies"). The content is data, not code: `data/<locale>.json`
holds, for every code in `app.loinc.CATALOGUE`, six plain-language strings
(name, what, why, high, low, affects) written from the MedlinePlus (NLM)
lab-test pages listed per code in `data/sources.json` - see README.md in
this folder for the writing rules and how the sources were verified.

Everything is checked at import time (every catalogue code in every
language, no unknown codes, no empty field, a MedlinePlus source for each
code), so a broken or incomplete glossary stops the API from starting
instead of leaving a blank on a patient's screen. No LLM is involved
anywhere: the text a user reads is exactly the text in these files.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import get_args

from .. import loinc
from ..schemas import Locale

VERSION = "glossary-v1"
LOCALES: tuple[str, ...] = get_args(Locale)
FIELDS = ("name", "what", "why", "high", "low", "affects")
SOURCE_PREFIX = "https://medlineplus.gov/"
DATA_DIR = Path(__file__).parent / "data"

# grouping used by /glossary and the trends screen (same order as app.trends)
CATEGORY_ORDER = ("sugar", "lipids", "blood_count", "kidney", "liver",
                  "thyroid", "electrolytes", "vitamins")


@dataclass(frozen=True)
class Entry:
    code: str
    category: str
    unit: str                # canonical display unit of the test
    name: str                # the test's name in this language
    what: str                # what the test measures
    why: str                 # why it is commonly done
    high: str                # what a result ABOVE the printed range can go with
    low: str                 # what a result BELOW the printed range can go with
    affects: str             # everyday things that move the result
    sources: tuple[str, ...]


def _read(name: str) -> dict:
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _validate(text: dict[str, dict], sources: dict) -> None:
    codes = [t.code for t in loinc.CATALOGUE]
    problems: list[str] = []
    for locale in LOCALES:
        entries = text[locale]
        problems += [f"{locale}: missing {c}" for c in codes if c not in entries]
        problems += [f"{locale}: unknown code {c}" for c in entries if c not in codes]
        for code, entry in entries.items():
            problems += [f"{locale}/{code}: unknown field {k}" for k in entry if k not in FIELDS]
            for field in FIELDS:
                value = entry.get(field)
                if not isinstance(value, str) or not value.strip():
                    problems.append(f"{locale}/{code}: empty field {field}")
    problems += [f"sources: missing {c}" for c in codes if c not in sources]
    problems += [f"sources: unknown code {c}" for c in sources if c not in codes]
    for code, urls in sources.items():
        if not urls or any(not u.startswith(SOURCE_PREFIX) for u in urls):
            problems.append(f"sources/{code}: every source must be a MedlinePlus page")
    if problems:
        raise RuntimeError("glossary data invalid:\n  " + "\n  ".join(problems))


_TEXT: dict[str, dict[str, dict[str, str]]] = {loc: _read(f"{loc}.json") for loc in LOCALES}
_SOURCES: dict[str, list[str]] = _read("sources.json")
_validate(_TEXT, _SOURCES)


def entry(code: str, locale: str) -> Entry | None:
    """The glossary entry for a LOINC code in one language (None when the
    code is not in the catalogue - callers never guess)."""
    test = loinc.BY_CODE.get(code)
    if test is None:
        return None
    t = _TEXT[locale][code]
    return Entry(code=code, category=test.category, unit=test.unit,
                 name=t["name"], what=t["what"], why=t["why"], high=t["high"],
                 low=t["low"], affects=t["affects"],
                 sources=tuple(_SOURCES[code]))


def entries(locale: str) -> list[Entry]:
    """Every entry, grouped by body system in the trends order, then in
    catalogue order within a group."""
    out = [entry(t.code, locale) for t in loinc.CATALOGUE]
    return sorted((e for e in out if e is not None),
                  key=lambda e: CATEGORY_ORDER.index(e.category))
