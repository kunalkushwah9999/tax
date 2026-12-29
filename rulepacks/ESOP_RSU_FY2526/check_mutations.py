"""25-mutant check for ESOP_RSU_FY2526 on isolated temporary copies (never mutates in place)."""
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
    Mutant("M01", "params/FY2025-26.json", '"value": 12,', '"value": 24,', "Raise listed holding 12m->24m"),
    Mutant("M02", "params/FY2025-26.json", '"value": 24,', '"value": 12,', "Lower unlisted/foreign holding 24m->12m"),
    Mutant("M03", "params/FY2025-26.json", '"value": "125000.00"', '"value": "100000.00"', "Shrink 112A cap 1.25L->1L"),
    Mutant("M04", "params/FY2025-26.json", '"id": "L_ALLOW_INTRA_LOSS_SETOFF",\n      "kind": "LEGAL",\n      "value": true,', '"id": "L_ALLOW_INTRA_LOSS_SETOFF",\n      "kind": "LEGAL",\n      "value": false,', "Disable intra-pack s.70 setoff"),
    Mutant("M05", "params/FY2025-26.json", '"id": "L_STARTUP_DEFERRAL_SUPPORTED",\n      "kind": "LEGAL",\n      "value": false,', '"id": "L_STARTUP_DEFERRAL_SUPPORTED",\n      "kind": "LEGAL",\n      "value": true,', "Allow startup deferral"),
    Mutant("M06", "params/FY2025-26.json", '"value": "CALENDAR_MONTHS"', '"value": "EXACT_DAYS_365_730"', "Flip default RD-ESOP-01"),
    Mutant("M07", "params/FY2025-26.json", '"value": "FMV_ONLY_S49_2AA"', '"value": "HIGHER_OF_FMV_AND_PRICE_PAID"', "Flip default RD-ESOP-02"),
    Mutant("M08", "params/FY2025-26.json", '"value": "INR"', '"value": "USD"', "Flip required currency INR->USD"),
    Mutant("M09", "params/FY2025-26.json", '"value": "ROUND_HALF_UP"', '"value": "ROUND_DOWN"', "Change rounding mode HALF_UP->DOWN"),
    Mutant("M10", "params/FY2025-26.json", '"value": [\n        "INDIVIDUAL"\n      ]', '"value": [\n        "INDIVIDUAL",\n        "HUF"\n      ]', "Allow HUF taxpayer"),
    Mutant("M11", "reference_model.py", "is_long = s[\"sale_date\"] > cutoff", "is_long = s[\"sale_date\"] >= cutoff", "Strict > boundary to >= on months"),
    Mutant("M12", "reference_model.py", 'else:\n            cost_unit = s["fmv"]', 'else:\n            cost_unit = s["exercise_price"]', "Use strike price instead of s.49(2AA) FMV"),
    Mutant("M13", "reference_model.py", "taxable_perq = raw_perq.quantize(CENT, rounding=mode) if (lot[\"in_fy_exercise\"] and raw_perq > ZERO) else ZERO", "taxable_perq = raw_perq.quantize(CENT, rounding=mode) if raw_perq > ZERO else ZERO", "Include prior-FY exercises in FY2526 salary perquisite"),
    Mutant("M14", "reference_model.py", 'if lot["sold_accum"] + shares_sold > lot["shares"]:', 'if lot["sold_accum"] + shares_sold > lot["shares"] + Decimal("1"):', "Relax oversell shares check"),
    Mutant("M15", "reference_model.py", 'if sdate < lot["exercise_date"]:', 'if False:', "Allow sale before exercise date"),
    Mutant("M16", "reference_model.py", 'if gdate > ex_date:', 'if False:', "Allow grant_date after exercise_date"),
    Mutant("M17", "reference_model.py", 'if stype in ("UNLISTED_INDIA", "FOREIGN_SHARE"):', 'if False:', "Skip valuation_source_note on foreign/unlisted"),
    Mutant("M18", "reference_model.py", 'if fmv_raw is None:', 'if False:', "Skip missing FMV block"),
    Mutant("M19", "reference_model.py", 'if ex_date > fy_end:', 'if False:', "Allow post-FY exercise dates"),
    Mutant("M20", "reference_model.py", 'if doc["period"] != expected_period:', 'if False:', "Skip period check"),
    Mutant("M21", "reference_model.py", 'if doc["act"] != expected_act:', 'if False:', "Skip act check"),
    Mutant("M22", "reference_model.py", 'if val == "-0.00":', 'if val == "-0.000":', "Accept negative zero"),
    Mutant("M23", "reference_model.py", 'if doc.get("deferred_esop_tax_flagged") is True and not startup_deferral_supported:', 'if False:', "Skip adapter startup deferral block"),
    Mutant("M24", "reference_model.py", 'if doc.get("missing_esop_details") is True:', 'if False:', "Skip adapter missing ESOP schedule block"),
    Mutant("M25", "reference_model.py", 'return {k: False for k in CLAIMS_KEYS}', 'return {k: (k == "approved") for k in CLAIMS_KEYS}', "Flip claims.approved to True"),
]


def main() -> int:
    killed = 0
    survivors: list[str] = []
    for m in MUTANTS:
        with tempfile.TemporaryDirectory(prefix=f"esop_{m.mid}_") as tmp:
            dst = Path(tmp) / "ESOP_RSU_FY2526"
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
