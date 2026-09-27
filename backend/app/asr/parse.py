"""Transcript -> candidate vitals (regex-first, per the voice-slice plan:
"aaj sugar 140 tha" -> kind/value). Nothing is saved from here - the
endpoint returns candidates and the user confirms each one explicitly
(POST /vitals), the same verify-before-commit stance as extraction.

Handles English, romanized Hindi, Devanagari (Hindi) and Gurmukhi (Punjabi)
keywords - including the transliterated English Bhashini's Indic models
write ("ब्लड प्रेशर", "ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ", "ओवर") - native digits, and
"120 over 80" / "120 by 80" / "120/80" BP phrasings. Both engines usually
emit numerals as digits (Bhashini via its ITN post-processor), but not
always: Hindi/Punjabi number words the ITN missed are turned into digits
here first ("एक सौ तीस", "100 ਛਿਆਸੀ" -> 186), including a near-miss spelling
of a number word and a number glued to "ਬਟਾ" ("ਤੀਹਟਾ" -> "30 ਬਟਾ").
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
    # plus the spellings Bhashini writes for a spoken "BP": बीबी, and
    # "ਬੀ ਪੀ ਜਿਹੜਾ" run together as "ਬੀ ਪਿਹੜਾ" (owner tests, 2026-09-27)
    "bp": ("bp", "b.p", "b p", "blood pressure", "pressure", "बीपी", "बी पी",
           "बी.पी", "बीबी", "बी बी", "बी पि", "बिपी", "ब्लड प्रेशर", "प्रेशर",
           "रक्तचाप", "ਬੀਪੀ", "ਬੀ ਪੀ", "ਬੀ ਪਿ", "ਬੀਬੀ", "ਬੀ ਬੀ",
           "ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ", "ਪ੍ਰੈਸ਼ਰ"),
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
# a BP keyword's own two numbers, words allowed between them ("BP upar wala
# 130 aur neeche wala 85"): how far past the keyword to look
_BP_REACH = 80
# a keyword AFTER its number only wins with nothing before it
_AFTER_PENALTY = 20
_MAX_DISTANCE = 40


_HI_NUMBERS = (
    "शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह "
    "सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस "
    "उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस "
    "इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास "
    "इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ "
    "चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
    "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी "
    "छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे "
    "छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
_PA_NUMBERS = (
    "ਸਿਫ਼ਰ ਇੱਕ ਦੋ ਤਿੰਨ ਚਾਰ ਪੰਜ ਛੇ ਸੱਤ ਅੱਠ ਨੌਂ ਦਸ ਗਿਆਰਾਂ ਬਾਰਾਂ ਤੇਰਾਂ ਚੌਦਾਂ ਪੰਦਰਾਂ "
    "ਸੋਲਾਂ ਸਤਾਰਾਂ ਅਠਾਰਾਂ ਉੱਨੀ ਵੀਹ ਇੱਕੀ ਬਾਈ ਤੇਈ ਚੌਵੀ ਪੱਚੀ ਛੱਬੀ ਸਤਾਈ ਅਠਾਈ ਉਣੱਤੀ "
    "ਤੀਹ ਇਕੱਤੀ ਬੱਤੀ ਤੇਤੀ ਚੌਂਤੀ ਪੈਂਤੀ ਛੱਤੀ ਸੈਂਤੀ ਅਠੱਤੀ ਉਣਤਾਲੀ ਚਾਲੀ ਇਕਤਾਲੀ ਬਿਆਲੀ "
    "ਤਿਰਤਾਲੀ ਚੁਤਾਲੀ ਪੰਜਤਾਲੀ ਛਿਆਲੀ ਸੰਤਾਲੀ ਅਠਤਾਲੀ ਉਣੰਜਾ ਪੰਜਾਹ ਇਕਵੰਜਾ ਬਵੰਜਾ ਤਰਵੰਜਾ "
    "ਚਰਵੰਜਾ ਪਚਵੰਜਾ ਛਪੰਜਾ ਸਤਵੰਜਾ ਅਠਵੰਜਾ ਉਣਾਹਠ ਸੱਠ ਇਕਾਹਠ ਬਾਹਠ ਤਰੇਹਠ ਚੌਂਹਠ ਪੈਂਹਠ "
    "ਛਿਆਹਠ ਸਤਾਹਠ ਅਠਾਹਠ ਉਣੱਤਰ ਸੱਤਰ ਇਕਹੱਤਰ ਬਹੱਤਰ ਤਿਹੱਤਰ ਚੌਹੱਤਰ ਪੰਜੱਤਰ ਛਿਹੱਤਰ "
    "ਸਤੱਤਰ ਅਠੱਤਰ ਉਣਾਸੀ ਅੱਸੀ ਇਕਾਸੀ ਬਿਆਸੀ ਤਿਰਾਸੀ ਚੌਰਾਸੀ ਪਚਾਸੀ ਛਿਆਸੀ ਸਤਾਸੀ ਅਠਾਸੀ "
    "ਉਣਾਨਵੇਂ ਨੱਬੇ ਇਕਾਨਵੇਂ ਬਿਆਨਵੇਂ ਤਿਰਾਨਵੇਂ ਚੌਰਾਨਵੇਂ ਪਚਾਨਵੇਂ ਛਿਆਨਵੇਂ ਸਤਾਨਵੇਂ ਅਠਾਨਵੇਂ "
    "ਨੜਿਨਵੇਂ").split()
assert len(_HI_NUMBERS) == len(_PA_NUMBERS) == 100
# other spellings ASR writes for the same numbers
_NUMBER_VARIANTS = {"छः": 6, "छे": 6, "पाँच": 5, "नो": 9, "इक": 1, "ਇਕ": 1,
                    "ਉਨੀ": 19, "ਸਿਫਰ": 0}
# nasal marks vary freely in ASR spelling (पांच / पाँच, ਨੌਂ / ਨੌ)
_NASALS = dict.fromkeys(map(ord, "ंँੰਂ"))


def _key(word: str) -> str:
    return _normalize(word).translate(_NASALS)


_WORD_VALUE = {_key(w): n for words in (_HI_NUMBERS, _PA_NUMBERS)
               for n, w in enumerate(words)}
_WORD_VALUE.update({_key(w): n for w, n in _NUMBER_VARIANTS.items()})
_HUNDRED = {_key("सौ"), _key("ਸੌ")}
_HALF_HUNDREDS = {_key("डेढ़"): 150, _key("ਡੇਢ"): 150,
                  _key("ढाई"): 250, _key("ਢਾਈ"): 250}
# a number glued to the BP separator ("ਤੀਹਟਾ" = ਤੀਹ + ਬਟਾ)
_GLUED_SEP = {"ਬਟਾ": "ਬਟਾ", "ਟਾ": "ਬਟਾ", "बटा": "बटा", "टा": "बटा"}
_PUNCT = ",.!?।|;:"


def _distance1(a: str, b: str) -> bool:
    """Exactly one letter inserted, deleted or swapped for another."""
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i + (len(a) == len(b)):] == b[i + 1:]


def _word_number(word: str, after_hundred: bool) -> int | None:
    k = _key(word)
    if k in _WORD_VALUE:
        return _WORD_VALUE[k]
    # a near-miss spelling (ਛੇਹਤਰ for ਛਿਹੱਤਰ) counts only when it is long
    # enough not to be an everyday word one letter off (ਮੇਰਾ / ਤੇਰਾਂ) - or
    # right after "सौ"/"100", where a number is expected - and only when
    # exactly one number word is that close (ਛਿਆੀ is both ਛਿਆਸੀ and ਛਿਆਲੀ)
    if len(k) < (3 if after_hundred else 5):
        return None
    near = {n for w, n in _WORD_VALUE.items() if _distance1(k, w)}
    return near.pop() if len(near) == 1 else None


def _words_to_digits(text: str) -> str:
    """Hindi/Punjabi number words -> digits: "एक सौ तीस" -> "130"."""
    out: list[str] = []
    total: int | None = None    # a hundreds total the next number word adds to
    half = False                # the last word was डेढ़/ढाई, its सौ is due
    for raw in text.split():
        word = raw.strip(_PUNCT)
        k = _key(word)
        prev_small = (len(out) > 0 and out[-1].isdigit()
                      and 1 <= int(out[-1]) <= 9 and total is None)
        was_half, half = half, False
        if k in _HUNDRED:
            if was_half:
                continue
            if prev_small:       # "एक सौ" / "ਦੋ ਸੌ"
                total = int(out[-1]) * 100
                out[-1] = str(total)
            else:
                total = 100
                out.append("100")
            continue
        if k in _HALF_HUNDREDS:  # "डेढ़ सौ" - the सौ that follows is absorbed
            total = _HALF_HUNDREDS[k]
            half = True
            out.append(str(total))
            continue
        if word == "100":        # the ITN wrote the सौ, not the rest: "100 ਛਿਆਸੀ"
            total = 100
            out.append(raw)
            continue
        n = _word_number(word, total is not None)
        glued = None
        if n is None:
            for sep, sep_word in _GLUED_SEP.items():
                if k.endswith(sep) and len(k) > len(sep):
                    n = _word_number(k[:-len(sep)], total is not None)
                    if n is not None:
                        glued = sep_word
                        break
        if n is None:
            out.append(raw)
            total = None
            continue
        if total is not None and 1 <= n <= 99:
            out[-1] = str(total + n)
        else:
            out.append(str(n))
        total = None
        if glued:
            out.append(glued)
    return " ".join(out)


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
    text = _words_to_digits(_normalize(transcript.translate(_NATIVE_DIGITS)))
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

    # a BP keyword owns the next two numbers said after it, whatever words
    # sit between them ("ਬੀਪੀ 186 ਅਤੇ ਥੱਲੇ ਵਾਲਾ 100", "BP upar wala 130
    # neeche wala 85") - up to the next other vital's keyword. Numbers under
    # 20 are skipped ("BP do baar ..."); the larger is the systolic
    for s, e, kind in spans:
        if kind != "bp":
            continue
        stop = min([sp[0] for sp in spans if sp[0] >= e and sp[2] != "bp"]
                   + [e + _BP_REACH])
        nums = [m for m in _NUMBER.finditer(low, e, stop)
                if float(m.group()) >= 20
                and not any(a <= m.start() < b for a, b in used)][:2]
        if len(nums) < 2:
            continue
        a, b = float(nums[0].group()), float(nums[1].group())
        out.append(Candidate(kind="bp", value=max(a, b), value2=min(a, b),
                             unit=_UNITS["bp"],
                             matched=_window(text, s, nums[1].end())))
        used.append((nums[0].start(), nums[1].end()))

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
