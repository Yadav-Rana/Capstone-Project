"""Extract the lab-report subset from the MedOCR-Vision parquets.

The parquets carry no per-sample domain label (paths are anonymized to
train_00000.jpg style), so we classify rows by their ground-truth text:
lab reports are the long samples (README: 1,000-5,000 chars) containing
lab vocabulary; prescriptions/invoices are short and don't.

Output:
  eval/data/lab-reports/<split>_<row>.jpg   - report images (bytes as stored)
  eval/data/lab-reports/manifest.jsonl      - one line per image: file, split,
                                              row, chars, ground-truth text
Run:  uv run python eval/extract_lab_reports.py   (from vlm/)
"""

import json
import re
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

RAW = Path(__file__).parent / "data" / "raw" / "medocr-vision"
OUT = Path(__file__).parent / "data" / "lab-reports"

LAB_TERMS = re.compile(
    r"hemoglobin|haemoglobin|platelet|\bwbc\b|\brbc\b|leucocyte|leukocyte"
    r"|neutrophil|lymphocyte|monocyte|eosinophil|basophil|hematocrit"
    r"|haematocrit|\bmcv\b|\bmch\b|creatinine|\burea\b|bilirubin|sgpt|sgot"
    r"|\balt\b|\bast\b|alkaline phosphatase|glucose|cholesterol|triglyceride"
    r"|\bhdl\b|\bldl\b|\btsh\b|\bt3\b|\bt4\b|hba1c|widal|malaria|dengue"
    r"|reference range|ref\.? range|g/dl|mg/dl|/cumm|/cmm|cells/|iu/l|\bu/l"
    r"|\burine\b|\bserum\b|\bplasma\b|\bhbsag\b|\besr\b",
    re.IGNORECASE,
)
# medical-document header evidence (weaker than an actual test value)
HEADER_TERMS = re.compile(
    r"patholog|laborator|\blab\b|pathlab|path lab|diagnostic|hospital"
    r"|\buhid\b|patient|test report|investigation|referred by|\bdr\.",
    re.IGNORECASE,
)
NONLAB_TERMS = re.compile(
    r"invoice|receipt|subtotal|\bgst\b|\bvat\b|amount due|bill to|payment"
    r"|transaction|\bomr\b|account opening|\bifsc\b|application form"
    r"|total amount|advance|refund",
    re.IGNORECASE,
)
MIN_CHARS = 400  # short panels exist; real floor is evidence, not length


def classify(text: str) -> bool:
    if text is None or len(text) < MIN_CHARS:
        return False
    lab = len(LAB_TERMS.findall(text))
    header = len(HEADER_TERMS.findall(text))
    neg = len(NONLAB_TERMS.findall(text))
    # test-value vocabulary alone, or a little of it plus clear report framing
    if lab >= 3 or (lab >= 1 and header >= 3):
        return lab + header > 2 * neg  # billing/receipt language must not dominate
    return False


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    manifest_path = OUT / "manifest.jsonl"
    with manifest_path.open("w", encoding="utf-8") as manifest:
        for split in ("train", "validation", "test"):
            table = pq.read_table(RAW / f"{split}-00000-of-00001.parquet")
            images = table.column("image").combine_chunks()
            texts = table.column("text").to_pylist()
            blobs = images.field("bytes")
            for row, text in enumerate(texts):
                counts[f"{split}_total"] += 1
                if not classify(text):
                    continue
                name = f"{split}_{row:05d}.jpg"
                (OUT / name).write_bytes(blobs[row].as_py())
                manifest.write(
                    json.dumps(
                        {"file": name, "split": split, "row": row,
                         "chars": len(text), "text": text},
                        ensure_ascii=False,
                    ) + "\n"
                )
                counts[f"{split}_lab"] += 1
    for split in ("train", "validation", "test"):
        print(f"{split}: {counts[f'{split}_lab']} lab reports "
              f"of {counts[f'{split}_total']} rows")
    total = sum(counts[f"{s}_lab"] for s in ("train", "validation", "test"))
    print(f"total extracted: {total} (source dataset claims 426)")


if __name__ == "__main__":
    main()
