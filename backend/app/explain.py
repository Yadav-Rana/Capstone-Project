"""Grounded explanation of one extracted value - template assembly, no LLM.

PROJECT_OVERVIEW section 5: "Nothing is explained until the user verifies
the extraction" and "explanations are grounded ... always citing the range
printed on your report". So an explanation is built from exactly three
things and nothing else: the vetted glossary entry for the value's LOINC
code (app/glossary), the value's own checked fields (name, value, unit,
printed range) and plain arithmetic comparing the value with the range the
lab printed. The high/low paragraph is only released once the value is
confirmed or corrected; before that the API returns the test description
alone, so an unverified misread can never be "explained".
"""

from dataclasses import dataclass

from . import glossary, loinc, plausibility
from .predictions.values import parse_number
from .review import TRUSTED, ReviewedValue
from .trends import range_flag


@dataclass(frozen=True)
class Explanation:
    code: str
    checked: bool
    entry: glossary.Entry
    flag: str | None         # in | low | high | none - only once checked
    meaning: str | None      # entry.high / entry.low when the flag says so


def explain(value: ReviewedValue, locale: str) -> Explanation | None:
    """None when the (checked) name is not in the catalogue - the UI shows
    nothing rather than a guess."""
    code = loinc.code_for(value.name, value.unit)
    if code is None:
        return None
    entry = glossary.entry(code, locale)
    if entry is None:
        return None
    if value.status not in TRUSTED:
        return Explanation(code=code, checked=False, entry=entry, flag=None, meaning=None)
    number = parse_number(value.value)
    check = plausibility.check_value(value)
    if number is None or (check and check.problem == "impossible"):
        # a value that cannot be real is never interpreted, even when the
        # user kept it as printed
        flag = "none"
    elif check is not None:   # range_reversed: nothing to compare against
        flag = "none"
    else:
        flag = range_flag(number, parse_number(value.ref_low), parse_number(value.ref_high))
    meaning = entry.high if flag == "high" else entry.low if flag == "low" else None
    return Explanation(code=code, checked=True, entry=entry, flag=flag, meaning=meaning)
