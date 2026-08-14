"""Score a bench results dir against manifest.jsonl ground-truth text.

Usage (from vlm/):
    uv run python eval/score_benchmark.py [--pages 12] [--dir eval/results/bench-3b-v1]
    uv run python eval/score_benchmark.py --dir eval/results/bench-3b-v2

The ground truth is free-form transcription text (no structured labels), so
scoring is text-grounding based and fully generic - nothing is keyed to any
specific page:

Precision side (hallucination check) - for every extracted item:
    value_grounded  the value string occurs in the GT text (digit-boundary
                    aware, comma-insensitive), i.e. the model did not invent it
    name_grounded   the item name's tokens occur in the GT text
    A value the GT never printed is a hallucination candidate; these are listed
    in the report for eyeball review.

Recall side - candidate (name, value) pairs are mined from the GT with two
generic patterns (markdown-ish `| name | value |` table cells and `name: value`
colon pairs), filtered by a domain-generic stoplist (document metadata like
bill/age/date - never specific test names or files). Recall = mined pairs that
some extracted item matches on value + name overlap.

Completeness signals: item_count_claimed vs items extracted; decimal-token
coverage (share of decimal numbers in GT that appear among extracted values).

Writes <dir>/report.json and prints a per-page table + aggregate.
"""

import argparse
import importlib.util
import json
import re
from pathlib import Path

VLM_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = VLM_DIR / "eval" / "data" / "lab-reports"

# re-validate stored docs with the CURRENT validator (validator fixes apply
# retroactively without re-running the model; meta only keeps the run snapshot)
_spec = importlib.util.spec_from_file_location(
    "validate", VLM_DIR / "contract" / "validate.py")
_validate_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_validate_mod)
contract_validate = _validate_mod.validate

QUALITATIVE = r"negative|positive|reactive|non[- ]?reactive|nil|absent|present|trace"
# For mining, a value chunk must START with a digit (not < or >): "< 0.50 mg/dL"
# chunks are reference bounds in every observed layout, and pairing them with the
# preceding unit chunk would fabricate pairs like ("mg/dl", 0.5).
VALUE_RE = re.compile(rf"^\d[\d.,]*|^(?:{QUALITATIVE})\b", re.IGNORECASE)
NUM_TOKEN = re.compile(r"[<>]?\d[\d.]*")
COLON_PAIR = re.compile(
    r"([A-Za-z][A-Za-z0-9 .()/%&'+-]{2,50}?)\s*:\s*([<>]?\s?\d[\d.,]*)")
DECIMAL = re.compile(r"(?<![\d.])\d+\.\d+(?![\d.])")

# Document-metadata words (generic to any medical report, not any specific page):
# pairs whose name contains one of these are bookkeeping, not measurements.
META_WORDS = {"bill", "age", "ipno", "uhid", "no", "nos", "sno", "srno", "phone",
              "mob", "regd", "reg", "pin", "room", "bed", "ward", "date", "time",
              "page", "opd", "ipd", "ser", "id", "lrn", "hospital", "clinic",
              "centre", "center", "cashless", "insurance", "claim", "tariff",
              "services", "amount", "paid", "charges",
              # credential/signature lines ("MBBS DCP PATHOLOGIST KMC 80778")
              "mbbs", "md", "dcp", "dnb", "dmlt", "pathologist", "technician",
              "consultant", "doctor", "dr",
              # working-hours / day-of-week prose ("8:00 am to 8:00 pm Sunday")
              "am", "pm", "sunday", "monday", "tuesday", "wednesday", "thursday",
              "friday", "saturday", "timing", "timings"}
# A value cell that is a range ("56.0 - 156.0") is a reference range, not a
# result - mining it would pair a unit/name cell with the ref-low.
RANGE_CELL = re.compile(r"\d\s*(?:-|–|to)\s*[\d.]")
# Table-header / label words that name no test; pairs led by them are dropped.
# Includes prose-section labels whose ": 1." numbered lists are not values.
HEADER_WORDS = {"parameter", "parameters", "result", "results", "value", "values",
                "unit", "units", "reference", "range", "normal", "test",
                "investigation", "method", "note", "notes", "impression",
                "comment", "comments", "remark", "remarks", "advice",
                "interpretation"}


def norm(s: str) -> str:
    s = s.replace(" ", " ").replace("*", " ")
    s = s.replace(chr(8211), "-").replace("â€“", "-")  # en-dash, incl. mojibake
    return re.sub(r"\s+", " ", s).strip().lower()


def tokens(s: str) -> list[str]:
    return re.findall(r"[a-z][a-z0-9]+|[a-z]", norm(s))


def canon_num(num: str) -> str:
    """String-only number normalization - no float round-trip, so 7+
    significant digits and lakh-scale counts never round or collide
    ('1500000' stays '1500000', never '1.5e+06'; '1234.5678' is untouched).
    '9.10' -> '9.1', '007' -> '7', '0.230' -> '0.23'."""
    num = num.rstrip(".")
    if "." in num:
        head, _, frac = num.partition(".")
        head, frac = head.lstrip("0") or "0", frac.rstrip("0")
        return head + "." + frac if frac else head
    return num.lstrip("0") or "0"


def canon_value(v: str) -> str:
    """'1,97,000' -> '197000'; '9.10' -> '9.1'; '0.23 mg/dL' -> '0.23' (a unit
    tail with no digits collapses - '4.4 - 5.2' does NOT, ranges are preserved);
    'Negative' -> 'negative'."""
    v = norm(v).replace(",", "")
    stripped = v.replace(" ", "")
    m = NUM_TOKEN.match(stripped)
    if m and not re.search(r"\d", stripped[m.end():]):
        num = m.group(0).lstrip("<>")
        prefix = "<" if stripped.startswith("<") else \
            ">" if stripped.startswith(">") else ""
        return prefix + canon_num(num)
    return v


def split_number(v: str) -> tuple[str | None, str]:
    """('0.23', 'mg/dl') for '0.23 mg/dl'; (None, v) if no leading number."""
    stripped = norm(v).replace(",", "").replace(" ", "")
    m = NUM_TOKEN.match(stripped)
    if m:
        return m.group(0), stripped[m.end():]
    return None, v


def value_core(v: str) -> str:
    """The measurement inside a value string, annotations stripped: '9.10[L]'
    -> '9.10', '13.2 *' -> '13.2'. Generic bracket/flag-mark removal only -
    the digits themselves are never touched."""
    v = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", v)
    return v.replace("*", " ").replace("#", " ").strip()


def value_in_text(value: str, gt_nocomma: str) -> bool:
    v = norm(value).replace(",", "").lstrip("<> ").strip()
    if not v or not any(c.isalnum() for c in v):
        return False  # punctuation-only is never a value, never "found in text"
    if re.fullmatch(r"[\d.]+", v):
        v = v.rstrip(".")

        # digit-boundary match so 4.9 does not match inside 4.96; trailing-zero
        # tolerance (9.1 ~ 9.10, 9 ~ 9.00) is only ever allowed ACROSS a
        # decimal point - never by appending zeros to an integer, or 45 would
        # match 450 and a hallucinated 5.00 would match a printed 500
        def num_pat(n: str) -> re.Pattern:
            if "." in n:
                return re.compile(rf"(?<![\d.]){re.escape(n)}0*(?![\d.])")
            return re.compile(rf"(?<![\d.]){re.escape(n)}(?:\.0+)?(?![\d.])")

        pats = [num_pat(v)]
        core = v.rstrip("0").rstrip(".") if "." in v else v
        if core != v:
            pats.append(num_pat(core))
        return any(p.search(gt_nocomma) for p in pats)
    return bool(re.search(rf"\b{re.escape(v)}\b", gt_nocomma))


def name_in_text(name: str, gt_norm: str, gt_tokens: set[str]) -> bool:
    if norm(name) and norm(name) in gt_norm:
        return True
    toks = [t for t in tokens(name) if len(t) >= 2]
    if not toks:
        return False
    hit = sum(1 for t in toks if t in gt_tokens)
    return hit / len(toks) >= 0.6


def is_meta_or_header(name: str) -> bool:
    toks = set(tokens(name))
    return bool(toks & META_WORDS) or (toks and toks <= HEADER_WORDS)


def looks_like_date_or_time(text: str, start: int, end: int) -> bool:
    tail = text[end:end + 4]
    return bool(re.match(r"[-/:]\s?[A-Za-z0-9]", tail))


def clean_name(name: str) -> str:
    """Strip HTML-artifact suffixes ('HEMOGLOBIN<br>Method - ...' -> 'HEMOGLOBIN')."""
    return re.split(r"<br\s*/?>", name, flags=re.IGNORECASE)[0].strip()


def is_name_chunk(chunk: str) -> bool:
    """A chunk that can be (part of) a test name: leads with a letter, is not a
    key:value of its own, and has no multi-digit run (dates/IDs/values)."""
    return bool(chunk and re.match(r"[A-Za-z]", chunk) and ":" not in chunk
                and not re.search(r"\d{2,}", chunk) and len(chunk) <= 60
                and not VALUE_RE.match(chunk) and tokens(chunk))


def trailing_name(chunk: str) -> str | None:
    """Rescue a name glued to the tail of a mixed chunk. Columnar reports often
    separate rows by a SINGLE space, so a chunk can be '36 - 48 MCV' (previous
    row's ref range + next row's name). Returns the trailing alpha segment
    (capped at 4 words) if it stands alone as a name."""
    m = re.search(r"[A-Za-z][A-Za-z .()'/%&+-]*$", chunk)
    if not m:
        return None
    cand = " ".join(m.group(0).split()[-4:]).strip()
    return cand if is_name_chunk(cand) else None


def mine_pairs(gt: str) -> list[tuple[str, str]]:
    """Mine candidate (name, value) pairs from GT text, format-agnostically.

    Chunk walk: the three observed GT layouts (markdown pipe tables, columnar
    plain text aligned with wide space runs, 'name: value' prose) all reduce to
    chunks split on `2+ spaces or |`, where a result value chunk directly
    follows its name chunk(s). A value pairs with up to 2 preceding name-like
    chunks (2, because columnar reports may put a method column between name
    and value); match-time token overlap tolerates the extra words.
    """
    text = clean_name_free(gt)
    pairs = {}
    chunks = []
    for c in re.split(r"\s{2,}|\|", text):
        c = re.sub(r"^[^A-Za-z0-9(<>]+", "", clean_name(c.strip())).strip()
        if c:
            chunks.append(c)
    for i, c in enumerate(chunks):
        if not VALUE_RE.match(c) or RANGE_CELL.search(c):
            continue
        m = NUM_TOKEN.match(c.replace(",", ""))
        value = m.group(0) if m else re.match(
            rf"(?:{QUALITATIVE})", c, re.IGNORECASE).group(0)
        if re.fullmatch(r"\d{7,}", value.replace(".", "")):
            continue  # 7+ digit bare integers are IDs, not measurements
        names, j = [], i - 1
        while j >= 0 and len(names) < 2:
            if is_meta_or_header(chunks[j]):
                break  # pure header/metadata chunk = hard name boundary
            if is_name_chunk(chunks[j]):
                names.insert(0, chunks[j])
                j -= 1
                continue
            t = trailing_name(chunks[j])
            if t and not is_meta_or_header(t):
                names.insert(0, t)
            break
        if not names:
            continue
        name = " ".join(names)
        if is_meta_or_header(name):
            continue
        pairs[(norm(name), canon_value(value))] = (name, value)
    # "name: 29" colon pairs (prose style)
    for m in COLON_PAIR.finditer(text):
        name, value = clean_name(m.group(1)), m.group(2).strip()
        if "|" in m.group(0) or is_meta_or_header(name):
            continue
        if re.match(r"\s*(?:-|to)\s*[\d.]", text[m.end(2):], re.IGNORECASE):
            continue  # 'PCV : 36 - 46' is a printed range, not a result
        if re.fullmatch(r"\d{7,}", value.replace(",", "").replace(".", "")):
            continue  # 7+ digit bare integers are IDs, not measurements
        if re.search(r"\d{2,}", name):  # date/year/ID fragments are not names
            continue
        if looks_like_date_or_time(text, m.start(2), m.end(2)):
            continue
        if set(tokens(name)) & HEADER_WORDS:
            continue
        pairs[(norm(name), canon_value(value))] = (name, value)
    # merge near-duplicates (same value, overlapping names - e.g. a report that
    # prints its table again in a summary section); keep the shortest name
    merged: list[tuple[str, str]] = []
    for name, value in sorted(pairs.values(), key=lambda p: len(p[0])):
        if any(canon_value(v) == canon_value(value) and names_overlap(n, name)
               for n, v in merged):
            continue
        merged.append((name, value))
    return merged


def clean_name_free(gt: str) -> str:
    """Text prepared for mining: markdown emphasis and dash variants normalized."""
    return gt.replace("*", " ").replace(chr(8211), "-").replace("â€“", "-")


def names_overlap(a: str, b: str) -> bool:
    na, nb = norm(a), norm(b)
    if na in nb or nb in na:
        return True
    ca, cb = re.sub(r"[^a-z0-9]", "", na), re.sub(r"[^a-z0-9]", "", nb)
    if ca and cb and (ca in cb or cb in ca):  # 'M C H' vs 'MCH', 'S.G.O.T.' vs 'SGOT'
        return True
    ta, tb = set(tokens(a)), set(tokens(b))
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    return inter / min(len(ta), len(tb)) >= 0.5


def duplicate_ratio(names: list[str]) -> float:
    """Share of entries that repeat an earlier one (case/space-insensitive).
    A degenerate model loop drives this toward 1.0."""
    if not names:
        return 0.0
    seen, dupes = set(), 0
    for n in names:
        key = norm(n)
        dupes += key in seen
        seen.add(key)
    return round(dupes / len(names), 3)


def classify_failure(raw: str, parse_error: str | None) -> str | None:
    """Why a page produced no usable JSON - generic signals only."""
    if not parse_error:
        return None
    names = re.findall(r'"name"\s*:\s*"([^"]*)"', raw)
    looped = duplicate_ratio(names) >= 0.5 and len(names) >= 4
    truncated = not raw.rstrip().endswith("}")
    if looped and truncated:
        return "repetition_loop_then_context_exhausted"
    if looped:
        return "repetition_loop"
    if truncated:
        return "truncated_output"
    return "malformed_json"


def score_page(doc: dict | None, meta: dict | None, gt: str,
               raw: str = "") -> dict:
    gt_norm = norm(gt)
    gt_nocomma = gt_norm.replace(",", "")
    gt_toks = set(tokens(gt))
    mined = mine_pairs(gt)

    row = {
        "items": 0, "value_items": 0, "missing_value_items": 0, "note_items": 0,
        "value_grounded": 0, "value_flag_leaks": 0,
        "value_unit_leaks": 0, "name_grounded": 0, "pair_grounded": 0,
        "mined_pairs": len(mined), "mined_recalled": 0,
        "count_claimed": None, "contract_valid": None, "seconds": None,
        "box_audit": None, "hallucination_candidates": [],
        # gt_decimals counts even when the page produced no parseable doc -
        # dropping a failed page from the denominator would inflate coverage
        "missed_pairs": [], "gt_decimals": len(set(DECIMAL.findall(gt_nocomma))),
        "gt_decimals_covered": 0,
        "duplicate_item_ratio": 0.0, "failure_mode": None,
    }
    if meta:
        row["seconds"] = meta.get("seconds")
        row["box_audit"] = meta.get("box_audit")
        row["failure_mode"] = classify_failure(raw, meta.get("parse_error"))
    if isinstance(doc, dict):
        row["contract_valid"] = not contract_validate(doc)
    elif meta:
        row["contract_valid"] = not meta.get("contract_errors")
    if not isinstance(doc, dict):
        row["missed_pairs"] = [f"{n}: {v}" for n, v in mined]
        return row

    items = doc.get("items", [])
    row["items"] = len(items)
    row["count_claimed"] = doc.get("item_count_claimed")
    row["duplicate_item_ratio"] = duplicate_ratio(
        [str(it.get("name") or "") for it in items])
    for it in items:
        name, value = it.get("name") or "", it.get("value")
        ng = name_in_text(name, gt_norm, gt_toks)
        row["name_grounded"] += ng
        # A null value on a note is contract-correct, not a missing result.
        # Tracked separately so a model can't dodge the value metrics by
        # calling everything a note - a note explosion shows up in note_items.
        if it.get("kind") == "note" and value is None:
            row["note_items"] += 1
            continue
        # A value with no letter or digit ("", "-", "--") is a non-value: the
        # engine read nothing. Counted as missing, never as a grounded value.
        if value is None or not any(c.isalnum() for c in str(value)):
            row["missing_value_items"] += 1
            continue
        row["value_items"] += 1
        # hallucination check runs on the measurement core so a leaked [L]/[H]
        # flag (a format deviation, tracked separately) is not scored as an
        # invented number
        core = value_core(str(value))
        vg = value_in_text(core, gt_nocomma) if core else False
        row["value_grounded"] += vg
        row["value_flag_leaks"] += vg and core != str(value).strip()
        num, tail = split_number(core)
        row["value_unit_leaks"] += bool(num and tail and not re.search(r"\d", tail))
        row["pair_grounded"] += ng and vg
        if not vg:
            row["hallucination_candidates"].append(
                f"{name} = {value!r} (raw: {it.get('raw_text', '')[:60]})")
    # every number the extraction captured anywhere (value or ref bounds; a
    # range crammed into ref_low still yields both its numbers)
    ext_numbers = {canon_value(n)
                   for it in items for f in ("value", "ref_low", "ref_high")
                   if it.get(f) is not None
                   for n in NUM_TOKEN.findall(norm(str(it[f])).replace(",", ""))}
    ext_numbers |= {n.lstrip("<>") for n in ext_numbers}
    for disp_name, disp_value in mined:
        matched = any(
            it.get("value") is not None
            and canon_value(value_core(str(it["value"]))) == canon_value(disp_value)
            and names_overlap(it.get("name") or "", disp_name)
            for it in items)
        row["mined_recalled"] += matched
        if not matched:
            row["missed_pairs"].append(f"{disp_name}: {disp_value}")

    row["gt_decimals_covered"] = sum(
        1 for d in set(DECIMAL.findall(gt_nocomma))
        if canon_value(d) in ext_numbers)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=None,
                    help="score this stride sample instead of whatever results exist "
                         "(default: score every result present in --dir)")
    ap.add_argument("--dir", type=Path,
                    default=VLM_DIR / "eval" / "results" / "bench-3b-v1")
    ap.add_argument("--verbose", action="store_true",
                    help="list hallucination candidates and missed pairs per page")
    args = ap.parse_args()

    rows = [json.loads(l) for l in
            (DATA_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    if args.pages:
        n = min(args.pages, len(rows))  # a wider stride would repeat rows and
        selection = [rows[i * len(rows) // n] for i in range(n)]  # double-count
    else:
        # score whatever has been run - keeps scoring independent of sample size
        by_stem = {Path(r["file"]).stem: r for r in rows}
        selection = [by_stem[p.name[:-len(".meta.json")]]
                     for p in sorted(args.dir.glob("*.meta.json"))
                     if p.name[:-len(".meta.json")] in by_stem]
        if not selection:
            print(f"no results found in {args.dir}")
            return 0

    report, agg = {}, {"items": 0, "value_items": 0, "missing_value_items": 0,
                       "note_items": 0,
                       "value_grounded": 0, "value_flag_leaks": 0,
                       "value_unit_leaks": 0,
                       "name_grounded": 0, "pair_grounded": 0, "mined_pairs": 0,
                       "mined_recalled": 0, "gt_decimals": 0, "gt_decimals_covered": 0}
    print(f"{'page':<16}{'items':>6}{'val-gnd':>9}{'name-gnd':>9}"
          f"{'recall':>8}{'dec-cov':>9}{'claim':>7}{'valid':>7}{'sec':>7}")
    for entry in selection:
        stem = Path(entry["file"]).stem
        doc_path, meta_path = args.dir / f"{stem}.json", args.dir / f"{stem}.meta.json"
        doc = json.loads(doc_path.read_text(encoding="utf-8")) if doc_path.exists() else None
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else None
        if doc is None and meta is None:
            print(f"{stem:<16}   (not run yet)")
            continue
        raw_path = args.dir / f"{stem}.raw.txt"
        raw = raw_path.read_text(encoding="utf-8") if raw_path.exists() else ""
        r = score_page(doc, meta, entry["text"], raw)
        report[stem] = r
        for k in agg:
            agg[k] += r[k]
        vg = f"{r['value_grounded']}/{r['value_items']}"
        if r["missing_value_items"]:
            vg += f"(-{r['missing_value_items']})"
        ng = f"{r['name_grounded']}/{r['items']}"
        rc = f"{r['mined_recalled']}/{r['mined_pairs']}"
        dc = f"{r['gt_decimals_covered']}/{r['gt_decimals']}"
        print(f"{stem:<16}{r['items']:>6}{vg:>9}{ng:>9}{rc:>8}{dc:>9}"
              f"{str(r['count_claimed']):>7}{str(r['contract_valid']):>7}"
              f"{str(r['seconds']):>7}"
              + (f"  {r['failure_mode']}" if r["failure_mode"] else ""))
        if args.verbose:
            for h in r["hallucination_candidates"]:
                print(f"    HALLUC? {h}")
            for p in r["missed_pairs"]:
                print(f"    missed  {p}")

    if report:
        def rate(n, d):
            return round(n / d, 3) if d else None
        summary = {
            "pages_scored": len(report),
            "value_grounded_rate": rate(agg["value_grounded"], agg["value_items"]),
            "items_with_a_value_rate": rate(
                agg["value_items"], agg["value_items"] + agg["missing_value_items"]),
            "value_flag_leak_rate": rate(agg["value_flag_leaks"], agg["value_items"]),
            "value_unit_leak_rate": rate(agg["value_unit_leaks"], agg["value_items"]),
            "name_grounded_rate": rate(agg["name_grounded"], agg["items"]),
            "pair_grounded_rate": rate(agg["pair_grounded"], agg["value_items"]),
            "mined_pair_recall": rate(agg["mined_recalled"], agg["mined_pairs"]),
            "gt_decimal_coverage": rate(agg["gt_decimals_covered"], agg["gt_decimals"]),
            "note_item_rate": rate(agg["note_items"], agg["items"]),
            "total_items": agg["items"],
        }
        print("\naggregate:", json.dumps(summary, indent=2))
        (args.dir / "report.json").write_text(
            json.dumps({"summary": summary, "pages": report}, indent=2),
            encoding="utf-8")
        print(f"report -> {args.dir / 'report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
