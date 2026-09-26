"""Transcript -> candidate vitals (regex-first, per the voice-slice plan:
"aaj sugar 140 tha" -> kind/value). Nothing is saved from here - the
endpoint returns candidates and the user confirms each one explicitly
(POST /vitals), the same verify-before-commit stance as extraction.

Handles English, romanized Hindi, Devanagari (Hindi) and Gurmukhi (Punjabi)
keywords - including the transliterated English Bhashini's Indic models
write ("ब्लड प्रेशर", "ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ", "ओवर") - native digits, and
"120 over 80" / "120 by 80" / "120/80" BP phrasings. Both engines emit
numerals as digits (Bhashini via its ITN post-processor), which is what the
patterns target.
"""

import re
import unicodedata
from dataclasses import dataclass

_NATIVE_DIGITS = str.maketrans("०१२३४५६७८९੦੧੨੩੪੫੬੭੮੯",
                               "01234567890123456789")
# nukta (Devanagari, Gurmukhi) and Gurmukhi addak: spelling marks ASR output
# uses inconsistently (वज़न / वजन, ਬਲੱਡ / ਬਲਡ)
_DROP_MARKS = dict.fromkeys(map(ord, "़਼ੱ"))
# a vowel sign or virama repeated by the model (प्रेेशर)
_DOUBLED_SIGN = re.compile("([ा-्ਾ-੍])\\1+")


def _normalize(text: str) -> str:
    # NFD first: precomposed nukta letters (U+095C ड़) split into base + mark
    text = unicodedata.normalize("NFD", text).translate(_DROP_MARKS)
    return _DOUBLED_SIGN.sub(r"\1", unicodedata.normalize("NFC", text))


# keyword sets per vital kind (lowercased, normalized match)
_KEYWORDS = {kind: tuple(_normalize(w) for w in words) for kind, words in {
    "glucose": ("sugar", "glucose", "शुगर", "शूगर", "ग्लूकोज", "शक्कर",
                "sakkar", "ਸ਼ੂਗਰ", "ਸ਼ੁਗਰ", "ਗਲੂਕੋਜ਼", "ਖੰਡ"),
    "bp": ("bp", "b.p", "blood pressure", "pressure", "बीपी", "बी पी",
           "बी.पी", "ब्लड प्रेशर", "प्रेशर", "रक्तचाप", "ਬੀਪੀ", "ਬੀ ਪੀ",
           "ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ", "ਪ੍ਰੈਸ਼ਰ", "ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ"),
    "weight": ("weight", "wajan", "vajan", "वजन", "वेट", "kilo", "किलो",
               "ਭਾਰ", "ਵਜ਼ਨ", "ਵੇਟ", "ਕਿੱਲੋ", "ਕਿਲੋ"),
    "pulse": ("pulse", "heart rate", "पल्स", "हार्ट रेट", "नाड़ी", "नब्ज",
              "nabz", "dhadkan", "धड़कन", "ਨਬਜ਼", "ਪਲਸ", "ਧੜਕਣ"),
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
    r"(\d{2,3})\s*(?:/|over|by|par|batta|पर|बटा|बटे|से|ओवर|बाय|ਓਵਰ|ਬਟਾ|ਬਾਈ|ਬਾਇ)"
    r"\s*(\d{2,3})",
    re.IGNORECASE)
# "BP is 80 and 125", "bp 120, 80", "बीपी 130 और 85": two numbers joined by
# "and" (any language) or a comma. Only counts next to a BP keyword, and the
# larger number is the systolic whichever was said first (people often say
# the lower one first).
_BP_LOOSE = re.compile(
    r"(\d{2,3})\s*(?:,|and|aur|te|और|ਅਤੇ|ਤੇ)\s*(\d{2,3})", re.IGNORECASE)
_NUMBER = re.compile(r"\d{1,3}(?:\.\d+)?")
# a keyword AFTER its number only wins with nothing before it
_AFTER_PENALTY = 20
_MAX_DISTANCE = 40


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
    text = _normalize(transcript.translate(_NATIVE_DIGITS))
    low = text.lower()
    out: list[Candidate] = []
    used: list[tuple[int, int]] = []

    # BP pairs first - they would otherwise be eaten as two lone numbers
    for m in _BP_PAIR.finditer(low):
        sys_v, dia_v = float(m.group(1)), float(m.group(2))
        window = _window(low, m.start(), m.end(), radius=40)
        keyword = any(k in window for k in _KEYWORDS["bp"])
        if not (_BP_SYS[0] <= sys_v <= _BP_SYS[1]
                and _BP_DIA[0] <= dia_v <= _BP_DIA[1] and sys_v > dia_v):
            # outside the window: a stray "12/08" is a date, but a pair said
            # right after "BP" is a BP reading that came out wrong - kept,
            # so the plausibility check (app/plausibility.py) can say so
            # instead of its numbers turning into some other vital
            if keyword:
                out.append(Candidate(kind="bp", value=sys_v, value2=dia_v,
                                     unit=_UNITS["bp"],
                                     matched=_window(text, m.start(), m.end())))
                used.append((m.start(), m.end()))
            continue
        if keyword or "/" in m.group(0):
            out.append(Candidate(kind="bp", value=sys_v, value2=dia_v,
                                 unit=_UNITS["bp"],
                                 matched=_window(text, m.start(), m.end())))
            used.append((m.start(), m.end()))

    for m in _BP_LOOSE.finditer(low):
        if any(s <= m.start() < e for s, e in used):
            continue
        a, b = float(m.group(1)), float(m.group(2))
        sys_v, dia_v = max(a, b), min(a, b)
        window = _window(low, m.start(), m.end(), radius=40)
        if not any(k in window for k in _KEYWORDS["bp"]):
            continue
        # a loose pair needs its keyword either way; out of the window it
        # is kept for the plausibility check, like a "/" pair above
        if sys_v != dia_v:
            out.append(Candidate(kind="bp", value=sys_v, value2=dia_v,
                                 unit=_UNITS["bp"],
                                 matched=_window(text, m.start(), m.end())))
            used.append((m.start(), m.end()))

    # every keyword span of every kind (BP included, so a lone number after
    # "BP" cannot reach back past it to an earlier "sugar")
    spans = sorted((m.start(), m.end(), kind)
                   for kind, words in _KEYWORDS.items() for k in words
                   for m in re.finditer(re.escape(k), low))

    for m in _NUMBER.finditer(low):
        if any(s <= m.start() < e for s, e in used):
            continue
        value = float(m.group())
        # speech puts the keyword BEFORE its value ("sugar 140"): bind to the
        # nearest keyword before the number, else the nearest one after it
        before = [sp for sp in spans if sp[1] <= m.start()]
        after = [sp for sp in spans if sp[0] >= m.end()]
        options = []
        if before:
            s, e, kind = max(before, key=lambda sp: sp[1])
            options.append((m.start() - e, kind))
        if after:
            s, e, kind = min(after, key=lambda sp: sp[0])
            options.append((s - m.end() + _AFTER_PENALTY, kind))
        for dist, kind in sorted(options):
            if dist > _MAX_DISTANCE:
                continue
            if kind == "bp":
                # the nearest keyword is BP: a lone number there is half a
                # reading, never the value of the next vital along
                break
            lo, hi = _RANGES[kind]
            if lo <= value <= hi:
                out.append(Candidate(kind=kind, value=value, value2=None,
                                     unit=_UNITS[kind],
                                     matched=_window(text, m.start(), m.end())))
                used.append((m.start(), m.end()))
                break
    return out
