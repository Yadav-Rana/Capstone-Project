"""Transcript -> candidate vitals (regex-first, per the voice-slice plan:
"aaj sugar 140 tha" -> kind/value). Nothing is saved from here - the
endpoint returns candidates and the user confirms each one explicitly
(POST /vitals), the same verify-before-commit stance as extraction.

Handles English, romanized Hindi and Devanagari keywords (including the
transliterated English Bhashini's Hindi model writes: "ब्लड प्रेशर",
"बी पी", "ओवर"), Devanagari digits, and "120 over 80" / "120 by 80" /
"120/80" BP phrasings. Both engines emit numerals as digits (Bhashini via
its ITN post-processor), which is what the patterns target.
"""

import re
import unicodedata
from dataclasses import dataclass

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUKTA = "़"
_DOUBLED_SIGN = re.compile("([ा-्])\\1+")  # matras + virama


def _normalize(text: str) -> str:
    """ASR spelling noise that would dodge exact keyword matches: nukta
    variants (वज़न / वजन; NFC splits precomposed ड़ into ड + nukta) and
    doubled vowel signs (प्रेेशर)."""
    text = unicodedata.normalize("NFC", text).replace(_NUKTA, "")
    return _DOUBLED_SIGN.sub(r"\1", text)


# keyword sets per vital kind (lowercased, normalized match)
_KEYWORDS = {kind: tuple(_normalize(w) for w in words) for kind, words in {
    "glucose": ("sugar", "glucose", "शुगर", "शूगर", "ग्लूकोज", "शक्कर",
                "sakkar"),
    "bp": ("bp", "b.p", "blood pressure", "pressure", "बीपी", "बी पी",
           "बी.पी", "ब्लड प्रेशर", "प्रेशर", "रक्तचाप"),
    "weight": ("weight", "wajan", "vajan", "वजन", "वेट", "kilo", "किलो"),
    "pulse": ("pulse", "heart rate", "पल्स", "हार्ट रेट", "नाड़ी", "नब्ज",
              "nabz", "dhadkan", "धड़कन"),
}.items()}

# plausibility windows keep a date or a stray number from becoming a vital
_RANGES = {
    "glucose": (40, 600),   # mg/dL
    "weight": (20, 250),    # kg
    "pulse": (30, 220),     # bpm
}
_BP_SYS = (70, 260)
_BP_DIA = (40, 160)

_UNITS = {"glucose": "mg/dL", "weight": "kg", "pulse": "bpm", "bp": "mmHg"}

_BP_PAIR = re.compile(
    r"(\d{2,3})\s*(?:/|over|by|par|batta|पर|बटा|बटे|से|ओवर|बाय)\s*(\d{2,3})",
    re.IGNORECASE)
_NUMBER = re.compile(r"\d{1,3}(?:\.\d+)?")


@dataclass(frozen=True)
class Candidate:
    kind: str            # bp | glucose | weight | pulse
    value: float
    value2: float | None
    unit: str
    matched: str         # the transcript fragment that produced it


def _window(text: str, start: int, end: int, radius: int = 30) -> str:
    return text[max(0, start - radius):min(len(text), end + radius)]


def parse_vitals(transcript: str) -> list[Candidate]:
    text = _normalize(transcript.translate(_DEVANAGARI_DIGITS))
    low = text.lower()
    out: list[Candidate] = []
    used: list[tuple[int, int]] = []

    # BP pairs first - they would otherwise be eaten as two lone numbers
    for m in _BP_PAIR.finditer(low):
        sys_v, dia_v = float(m.group(1)), float(m.group(2))
        if not (_BP_SYS[0] <= sys_v <= _BP_SYS[1]
                and _BP_DIA[0] <= dia_v <= _BP_DIA[1] and sys_v > dia_v):
            continue
        window = _window(low, m.start(), m.end(), radius=40)
        if any(k in window for k in _KEYWORDS["bp"]) or "/" in m.group(0):
            out.append(Candidate(kind="bp", value=sys_v, value2=dia_v,
                                 unit=_UNITS["bp"],
                                 matched=_window(text, m.start(), m.end())))
            used.append((m.start(), m.end()))

    # keyword spans per kind, so each number binds to its NEAREST keyword
    # ("sugar 140 aur wajan 72" must not read 72 as glucose). Speech puts
    # the keyword BEFORE its value ("sugar 140"), so a keyword after the
    # number carries a distance penalty and only wins with nothing before.
    keyword_at: dict[str, list[tuple[int, int]]] = {}
    for kind in ("glucose", "weight", "pulse"):
        keyword_at[kind] = [(m.start(), m.end()) for k in _KEYWORDS[kind]
                            for m in re.finditer(re.escape(k), low)]

    for m in _NUMBER.finditer(low):
        if any(s <= m.start() < e for s, e in used):
            continue
        value = float(m.group())
        best: tuple[int, str] | None = None
        for kind in ("glucose", "weight", "pulse"):
            lo, hi = _RANGES[kind]
            if not lo <= value <= hi:
                continue
            for kw_start, kw_end in keyword_at[kind]:
                if kw_end <= m.start():
                    dist = m.start() - kw_end
                else:
                    dist = kw_start - m.end() + 20
                if dist <= 40 and (best is None or dist < best[0]):
                    best = (dist, kind)
        if best is not None:
            kind = best[1]
            out.append(Candidate(kind=kind, value=value, value2=None,
                                 unit=_UNITS[kind],
                                 matched=_window(text, m.start(), m.end())))
            used.append((m.start(), m.end()))
    return out
