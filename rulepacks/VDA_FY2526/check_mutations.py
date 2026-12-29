"""25-mutant check for VDA_FY2526 on isolated temporary copies (never mutates in place)."""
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
    Mutant("M01", "params/FY2025-26.json", '"value": "0.30"', '"value": "0.20"', "Change 115BBH rate 0.30->0.20"),
    Mutant("M02", "params/FY2025-26.json", '"id": "L_VDA_ALLOW_OTHER_DEDUCTIONS",\n      "kind": "LEGAL",\n      "value": false,', '"id": "L_VDA_ALLOW_OTHER_DEDUCTIONS",\n      "kind": "LEGAL",\n      "value": true,', "Allow other expenses deduction"),
    Mutant("M03", "params/FY2025-26.json", '"id": "L_VDA_ALLOW_LOSS_SETOFF",\n      "kind": "LEGAL",\n      "value": false,', '"id": "L_VDA_ALLOW_LOSS_SETOFF",\n      "kind": "LEGAL",\n      "value": true,', "Allow intra-VDA loss netting"),
    Mutant("M04", "params/FY2025-26.json", '"id": "L_VDA_ALLOW_LOSS_CARRY_FORWARD",\n      "kind": "LEGAL",\n      "value": false,', '"id": "L_VDA_ALLOW_LOSS_CARRY_FORWARD",\n      "kind": "LEGAL",\n      "value": true,', "Allow VDA loss carry forward"),
    Mutant("M05", "params/FY2025-26.json", '"value": "INR"', '"value": "USD"', "Flip required currency INR->USD"),
    Mutant("M06", "params/FY2025-26.json", '"value": [\n        "INDIVIDUAL"\n      ]', '"value": [\n        "INDIVIDUAL",\n        "HUF"\n      ]', "Allow HUF taxpayer"),
    Mutant("M07", "params/FY2025-26.json", '"value": "ROUND_HALF_UP"', '"value": "ROUND_DOWN"', "Change rounding mode HALF_UP->DOWN"),
    Mutant("M08", "params/FY2025-26.json", '"MINING",\n        "STAKING",\n        "AIRDROP",\n        "GIFT_RECEIPT",\n        "HARD_FORK"', '"GIFT_RECEIPT"', "Drop MINING/STAKING/AIRDROP block"),
    Mutant("M09", "reference_model.py", "if margin > ZERO:\n            taxable = margin\n            loss_ignored = ZERO\n            row_status = \"POSITIVE_TAXABLE_115BBH\"\n        elif margin < ZERO:\n            taxable = ZERO", "if True:\n            taxable = margin\n            loss_ignored = ZERO\n            row_status = \"POSITIVE_TAXABLE_115BBH\"\n        elif margin < ZERO:\n            taxable = ZERO", "Allow negative margin to net positive gains"),
    Mutant("M10", "reference_model.py", 'if allow_setoff and total_loss_ignored > ZERO:', 'if total_loss_ignored > ZERO:', "Force VDA loss netting even when param false"),
    Mutant("M11", "reference_model.py", 'if tds_194s > consideration:', 'if tds_194s > consideration + Decimal("100.00"):', "Relax TDS exceeds consideration check"),
    Mutant("M12", "reference_model.py", 'if tdate < fy_start or tdate > fy_end:', 'if False:', "Bypass FY date window check"),
    Mutant("M13", "reference_model.py", 'if adate > tdate:', 'if False:', "Bypass acquisition > transfer date check"),
    Mutant("M14", "reference_model.py", 'if cur != required_currency:', 'if False:', "Bypass foreign currency block"),
    Mutant("M15", "reference_model.py", 'if tx_type in blocked_non_transfers:', 'if False:', "Bypass non-transfer tx_type block"),
    Mutant("M16", "reference_model.py", 'if val == "-0.00":', 'if val == "-0.000":', "Accept negative zero"),
    Mutant("M17", "reference_model.py", 'if dec > max_abs:', 'if dec > max_abs + max_abs:', "Relax max amount cap"),
    Mutant("M18", "reference_model.py", 'if rid in seen_ids:', 'if False:', "Allow duplicate transfer IDs"),
    Mutant("M19", "reference_model.py", 'if doc["period"] != expected_period:', 'if False:', "Skip period check"),
    Mutant("M20", "reference_model.py", 'if doc["act"] != expected_act:', 'if False:', "Skip act check"),
    Mutant("M21", "reference_model.py", 'if doc.get("missing_vda_details") is True:', 'if False:', "Skip missing VDA adapter block"),
    Mutant("M22", "reference_model.py", 'if k in out:\n                raise PackBlockError("DUPLICATE_KEY"', 'if False:\n                raise PackBlockError("DUPLICATE_KEY"', "Allow duplicate JSON keys"),
    Mutant("M23", "reference_model.py", 'tds_total = total_tds_rows + norm["unattributed_tds_194s"]', 'tds_total = total_tds_rows', "Drop unattributed TDS 194S credit"),
    Mutant("M24", "reference_model.py", 'total_disallowed_exp += disallowed_exp', 'total_disallowed_exp += ZERO', "Zero out disallowed expenses audit"),
    Mutant("M25", "reference_model.py", 'return {k: False for k in CLAIMS_KEYS}', 'return {k: (k == "approved") for k in CLAIMS_KEYS}', "Flip claims.approved to True"),
]


def main() -> int:
    killed = 0
    survivors: list[str] = []
    for m in MUTANTS:
        with tempfile.TemporaryDirectory(prefix=f"vda_{m.mid}_") as tmp:
            dst = Path(tmp) / "VDA_FY2526"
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
