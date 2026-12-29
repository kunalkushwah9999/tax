"""25-mutant check for BFCL_FY2526 on isolated temporary copies (never mutates in place)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PACK_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Mutant:
    mid: str
    target_file: str
    old: str
    new: str
    description: str


MUTANTS: list[Mutant] = [
    Mutant("M01", "params/FY2025-26.json", '"value": 8,', '"value": 7,', "Shrink CF window 8->7"),
    Mutant("M02", "params/FY2025-26.json", '"value": 8,', '"value": 9,', "Expand CF window 8->9"),
    Mutant("M03", "params/FY2025-26.json", '"value": true,', '"value": false,', "Disable timely-return requirement"),
    Mutant("M04", "params/FY2025-26.json", '"value": "DISALLOW_BELATED"', '"value": "ALLOW_PROVISIONAL"', "Flip default RD-BFCL-01"),
    Mutant("M05", "params/FY2025-26.json", '"value": "TAX_RATE_DESCENDING"', '"value": "LOWEST_RATE_FIRST"', "Flip default RD-BFCL-02"),
    Mutant("M06", "params/FY2025-26.json", '"value": "RESTRICTED_LTCL_FIRST"', '"value": "OLDEST_AY_FIRST_FIFO"', "Flip default RD-BFCL-03"),
    Mutant("M07", "params/FY2025-26.json", '"L_BFCL_LTCL_TARGET_BUCKETS": {\n      "id": "L_BFCL_LTCL_TARGET_BUCKETS",\n      "kind": "LEGAL",\n      "value": [\n        "LTCG_112_INDEXED_OPTION",\n        "LTCG_112_NO_INDEX",\n        "LTCG_112A"\n      ]', '"L_BFCL_LTCL_TARGET_BUCKETS": {\n      "id": "L_BFCL_LTCL_TARGET_BUCKETS",\n      "kind": "LEGAL",\n      "value": [\n        "LTCG_112_INDEXED_OPTION",\n        "LTCG_112A"\n      ]', "Drop 112_NO_INDEX from LTCL targets"),
    Mutant("M08", "params/FY2025-26.json", '"value": [\n        "INDIVIDUAL"\n      ]', '"value": [\n        "INDIVIDUAL",\n        "HUF"\n      ]', "Allow HUF taxpayer"),
    Mutant("M09", "reference_model.py", "if age_ay > cf_years:", "if age_ay >= cf_years:", "Expire year-8 early (> to >=)"),
    Mutant("M10", "reference_model.py", "if ay_start >= current_ay_start:", "if ay_start > current_ay_start:", "Allow current AY in BF losses"),
    Mutant("M11", "params/FY2025-26.json", '"value": [\n        "VDA_115BBH"\n      ]', '"value": []', "Disable VDA no-setoff exclusion list"),
    Mutant("M12", "reference_model.py", 'b in ltcg_order_ltcl', 'b in ltcg_order_ltcl' if False else 'if b in ltcl_targets:', "Placeholder noop avoided"),
    Mutant("M13", "reference_model.py", 'val == "-0.00"', 'val == "-0.000"', "Accept negative zero"),
    Mutant("M14", "reference_model.py", 'if dec > max_abs:', 'if dec > max_abs + max_abs:', "Relax max amount cap"),
    Mutant("M15", "reference_model.py", 'if lot_id in seen_ids:', 'if False:', "Allow duplicate lot IDs"),
    Mutant("M16", "reference_model.py", 'if timeliness == "UNKNOWN":', 'if timeliness == "NONE_UNK":', "Allow UNKNOWN timeliness"),
    Mutant("M17", "reference_model.py", 'if rec["remaining_years_after_current"] == 0:', 'if rec["remaining_years_after_current"] < 0:', "Never expire year-8 remaining loss"),
    Mutant("M18", "reference_model.py", 'key=lambda x: (x["loss_ay_start"], x["loss_type"], x["id"])', 'key=lambda x: (-x["loss_ay_start"], x["loss_type"], x["id"])', "Reverse LIFO instead of FIFO"),
    Mutant("M19", "reference_model.py", 'if rec["loss_type"] == "LTCL":\n                _apply_lot_against(rec, ltcg_order_ltcl, "S74_LTCL_AGAINST_LTCG")', 'if rec["loss_type"] == "LTCL":\n                _apply_lot_against(rec, stcg_order, "S74_LTCL_AGAINST_LTCG")', "Misroute LTCL against STCG"),
    Mutant("M20", "reference_model.py", 'if doc["period"] != expected_period:', 'if False:', "Skip period check"),
    Mutant("M21", "reference_model.py", 'if doc["act"] != expected_act:', 'if False:', "Skip act check"),
    Mutant("M22", "reference_model.py", 'if doc.get("missing_bfcl_details") is True:', 'if False:', "Skip missing BFCL adapter block"),
    Mutant("M23", "reference_model.py", 'if k in out:\n                raise PackBlockError("DUPLICATE_KEY"', 'if False:\n                raise PackBlockError("DUPLICATE_KEY"', "Allow duplicate JSON keys"),
    Mutant("M24", "reference_model.py", '"ORDER_DEPENDENT"', '"NOT_ORDER_DEPENDENT"', "Drop ORDER_DEPENDENT warning code"),
    Mutant("M25", "reference_model.py", '"approved": False' if False else 'for k in CLAIMS_KEYS', 'for k in ()', "Strip claims dict"),
]

# Fix M12 & M25 cleanly to real surgical code edits
MUTANTS[11] = Mutant(
    "M12",
    "reference_model.py",
    'if requires_timely and lot["filing_timeliness"] == "BELATED" and rd_belated == "DISALLOW_BELATED":',
    'if False and requires_timely and lot["filing_timeliness"] == "BELATED" and rd_belated == "DISALLOW_BELATED":',
    "Allow belated BF loss under DISALLOW_BELATED",
)
MUTANTS[24] = Mutant(
    "M25",
    "reference_model.py",
    'return {k: False for k in CLAIMS_KEYS}',
    'return {k: (k == "approved") for k in CLAIMS_KEYS}',
    "Flip claims.approved to True",
)


def main() -> int:
    killed = 0
    survivors: list[str] = []
    for m in MUTANTS:
        with tempfile.TemporaryDirectory(prefix=f"bfcl_{m.mid}_") as tmp:
            dst = Path(tmp) / "BFCL_FY2526"
            shutil.copytree(PACK_DIR, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            tf = dst / m.target_file
            src = tf.read_text(encoding="utf-8")
            count = src.count(m.old)
            if count != 1:
                print(f"{m.mid} MATCH_ERROR (count={count}): {m.description}")
                survivors.append(m.mid)
                continue
            tf.write_text(src.replace(m.old, m.new, 1), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(dst), "-p", "test*.py"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode != 0:
                killed += 1
            else:
                print(f"SURVIVED {m.mid}: {m.description}")
                survivors.append(m.mid)
    print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
    return 0 if not survivors else 1


if __name__ == "__main__":
    raise SystemExit(main())
