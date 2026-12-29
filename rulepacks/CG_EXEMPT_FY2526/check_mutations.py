"""25-mutant check for CG_EXEMPT_FY2526 on isolated temporary copies (never mutates in place)."""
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
    Mutant("M01", "params/FY2025-26.json", '"54EC",\n        "54B"', '"54EC",\n        "54B",\n        "54GB"', "Allow unsourced 54GB"),
    Mutant("M02", "params/FY2025-26.json", '"id": "L_54_MAX_COST_CAP",\n      "kind": "LEGAL",\n      "value": "100000000.00"', '"id": "L_54_MAX_COST_CAP",\n      "kind": "LEGAL",\n      "value": "200000000.00"', "Double s.54 10Cr cap"),
    Mutant("M03", "params/FY2025-26.json", '"id": "L_54F_MAX_COST_CAP",\n      "kind": "LEGAL",\n      "value": "100000000.00"', '"id": "L_54F_MAX_COST_CAP",\n      "kind": "LEGAL",\n      "value": "200000000.00"', "Double s.54F 10Cr cap"),
    Mutant("M04", "params/FY2025-26.json", '"value": "20000000.00"', '"value": "50000000.00"', "Raise s.54 2-house 2Cr cap to 5Cr"),
    Mutant("M05", "params/FY2025-26.json", '"value": "5000000.00"', '"value": "10000000.00"', "Double s.54EC 50L cap to 1Cr"),
    Mutant("M06", "params/FY2025-26.json", '"value": 12,', '"value": 6,', "Shrink purchase before months 12->6"),
    Mutant("M07", "params/FY2025-26.json", '"value": 6,', '"value": 12,', "Expand s.54EC window 6->12 months"),
    Mutant("M08", "params/FY2025-26.json", '"value": "STRICT_POST_TRANSFER_ONLY"', '"value": "ALLOW_PRE_SALE_IF_WITHIN_3Y"', "Flip default RD-CGX-01"),
    Mutant("M09", "params/FY2025-26.json", '"value": "HIGHEST_TAX_RATE_BUCKET_FIRST"', '"value": "SORTED_BY_ID"', "Flip default RD-CGX-02"),
    Mutant("M10", "params/FY2025-26.json", '"value": "ROUND_HALF_UP"', '"value": "ROUND_DOWN"', "Change rounding HALF_UP->DOWN"),
    Mutant("M11", "params/FY2025-26.json", '"value": [\n        "INDIVIDUAL"\n      ]', '"value": [\n        "INDIVIDUAL",\n        "HUF"\n      ]', "Allow HUF taxpayer"),
    Mutant("M12", "reference_model.py", "if capped_cost >= c[\"net_consideration\"]:", "if True:", "Always treat s.54F as 100% exempt without proportion"),
    Mutant("M13", "reference_model.py", "if c[\"two_houses\"] and c[\"gain_amount\"] > norm[\"cap_54_two_house\"]:", "if c[\"two_houses\"] and c[\"gain_amount\"] >= norm[\"cap_54_two_house\"] + Decimal(\"10.00\"):", "Relax 2-house gain cap boundary"),
    Mutant("M14", "reference_model.py", "if c[\"owns_multi\"]:", "if False:", "Ignore multiple-house disqualification on 54F"),
    Mutant("M15", "reference_model.py", "if not c[\"prior_agri\"]:", "if False:", "Ignore prior 2yr agri use requirement on 54B"),
    Mutant("M16", "reference_model.py", 'elif sec == "54EC":\n                hi = _add_calendar_months(tdate, norm["m_54ec"])\n                window_ok = tdate <= inv_date <= hi', 'elif sec == "54EC":\n                hi = _add_calendar_months(tdate, norm["m_54ec"])\n                window_ok = tdate <= inv_date <= hi + datetime.timedelta(days=5)', "Extend 54EC deadline by 5 days"),
    Mutant("M17", "reference_model.py", "rem_54ec_cap -= eligible_for_cap", "rem_54ec_cap = rem_54ec_cap", "Fail to decrement aggregate 54EC cap"),
    Mutant("M18", "reference_model.py", "exempt_granted = min(computed, bucket_avail)", "exempt_granted = computed", "Fail to cap combined claims by remaining bucket balance"),
    Mutant("M19", "reference_model.py", "cgas_eligible = cgas_amt if (cgas_amt > ZERO and c[\"cgas_on_time\"]) else ZERO", "cgas_eligible = cgas_amt", "Allow late CGAS deposit"),
    Mutant("M20", "reference_model.py", 'if sec == "54EC" and cgas > ZERO:', 'if False:', "Allow CGAS on 54EC bonds"),
    Mutant("M21", "reference_model.py", 'if doc["period"] != expected_period:', 'if False:', "Skip period check"),
    Mutant("M22", "reference_model.py", 'if doc["act"] != expected_act:', 'if False:', "Skip act check"),
    Mutant("M23", "reference_model.py", 'if val == "-0.00":', 'if val == "-0.000":', "Accept negative zero"),
    Mutant("M24", "reference_model.py", 'if doc.get("missing_exempt_details") is True:', 'if False:', "Skip missing exempt details block"),
    Mutant("M25", "reference_model.py", 'return {k: False for k in CLAIMS_KEYS}', 'return {k: (k == "approved") for k in CLAIMS_KEYS}', "Flip claims.approved to True"),
]


def main() -> int:
    killed = 0
    survivors: list[str] = []
    for m in MUTANTS:
        with tempfile.TemporaryDirectory(prefix=f"cgx_{m.mid}_") as tmp:
            dst = Path(tmp) / "CG_EXEMPT_FY2526"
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
