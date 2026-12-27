"""WP A06 seeded differential fuzzer: engine (Orchestrator) vs independent calculator (A04)."""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import random
import sys
import time
from typing import Any

FUZZ_DIR = Path(__file__).resolve().parent
ASSURANCE_DIR = FUZZ_DIR.parent
REPO_ROOT = ASSURANCE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.assurance.calc.runner import compute_independent  # noqa: E402
from integration.engine.orchestrator import Orchestrator  # noqa: E402

# Boundary points (string decimals to keep pure Decimal arithmetic)
SAL_BOUNDARIES = [
    "0.00", "400000.00", "474999.00", "475000.00", "475004.00", "475005.00", "475010.00",
    "549999.00", "550000.00", "550004.00", "550005.00", "550010.00",
    "650000.00", "875000.00", "1050000.00", "1200000.00",
    "1274990.00", "1274999.00", "1275000.00", "1275004.00", "1275005.00", "1275010.00", "1285000.00",
    "1675000.00", "2075000.00", "2475000.00", "3500000.00",
    "5050000.00", "5074999.00", "5075000.00", "5075005.00", "5075010.00", "5175000.00",
]
INT_BOUNDARIES = ["0.00", "5000.00", "10000.00", "10001.00", "49999.00", "50000.00", "50010.00", "120000.00"]
DED_80C_BOUNDARIES = ["0.00", "50000.00", "149999.00", "150000.00", "200000.00"]
DED_80D_BOUNDARIES = ["0.00", "24999.00", "25000.00", "49999.00", "50000.00", "60000.00"]
DED_NPS_BOUNDARIES = ["0.00", "49999.00", "50000.00", "60000.00"]
DOBS = ["1995-07-10", "1966-04-01", "1966-04-02", "1946-04-01", "1946-04-02", "1938-11-20"]


def _fmt_paise(paise: int) -> str:
    rupees, rem = divmod(max(0, paise), 100)
    return f"{rupees}.{rem:02d}"


def generate_case(rng: random.Random, idx: int) -> dict[str, Any]:
    """Generate a synthetic RETURN_INPUT_V1 dict biased toward statutory boundaries."""
    use_boundary = (idx % 2 == 0)
    if use_boundary:
        sal_str = rng.choice(SAL_BOUNDARIES)
        sav_str = rng.choice(INT_BOUNDARIES)
        fd_str = rng.choice(INT_BOUNDARIES)
        d80c = rng.choice(DED_80C_BOUNDARIES)
        d80d = rng.choice(DED_80D_BOUNDARIES)
        dnps = rng.choice(DED_NPS_BOUNDARIES)
    else:
        sal_str = _fmt_paise(rng.randint(0, 520_000_000))
        sav_str = _fmt_paise(rng.randint(0, 15_000_000))
        fd_str = _fmt_paise(rng.randint(0, 30_000_000))
        d80c = _fmt_paise(rng.randint(0, 20_000_000))
        d80d = _fmt_paise(rng.randint(0, 6_000_000))
        dnps = _fmt_paise(rng.randint(0, 7_000_000))

    n_emps = 2 if rng.random() < 0.2 else 1  # not money
    if n_emps == 2:
        half = int(Decimal(sal_str) * 100) // 2
        other = int(Decimal(sal_str) * 100) - half
        emps = [
            {"id": "E1", "gross_salary_before_standard_deduction": _fmt_paise(half)},
            {"id": "E2", "gross_salary_before_standard_deduction": _fmt_paise(other)},
        ]
    else:
        emps = [{"id": "E1", "gross_salary_before_standard_deduction": sal_str}]

    regime = rng.choice(["NEW", "OLD", "BOTH"])
    return {
        "return_input_version": "1.0",
        "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": rng.choice(DOBS)},
        "regime": regime,
        "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
        "salary_by_employer": emps,
        "interest": {"eligible_savings": sav_str, "eligible_bank_fd": fd_str, "nonqualifying_deposit": "0.00"},
        "house_properties": [],
        "other_sources": {
            "interest_savings": "0.00", "interest_deposits": "0.00", "interest_refund": "0.00",
            "dividends": "0.00", "family_pension": "0.00", "gifts_non_relative_total": "0.00", "winnings": "0.00",
        },
        "deductions": {"80C": d80c, "80D": d80d, "80CCD_1B": dnps},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        "fact_status": {
            "salary": "CONFIRMED", "interest": "CONFIRMED", "house_property": "CONFIRMED",
            "other_sources": "CONFIRMED", "deductions": "CONFIRMED", "credits": "CONFIRMED",
        },
        "completeness": {"income_completeness": "CONFIRMED", "deduction_inventory_complete": True},
        "screening": {
            "business_income": False, "capital_gains": False, "house_property_income": False,
            "family_pension": False, "foreign_income": False, "foreign_assets": False,
            "foreign_signing_authority": False, "company_director": False, "unlisted_equity": False,
            "deferred_esop_tax": False, "tds_194N": False, "brought_forward_losses": False,
            "carry_forward_losses": False, "vda_income": False, "lottery_or_special_rate_income": False,
            "agricultural_income": False, "salary_exemptions_or_professional_tax": False,
            "employer_nps_deduction": False, "other_unmodelled_income_or_deduction": False,
        },
        "unmodelled_income": None,
    }


def _to_golden_adapter(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "case_id": "FUZZ",
        "period": doc["period"],
        "taxpayer_type": doc["taxpayer"]["type"],
        "residency": doc["taxpayer"]["residency"],
        "dob": doc["taxpayer"]["dob"],
        "regime": doc["regime"],
        "salary_by_employer": doc["salary_by_employer"],
        "interest": doc["interest"],
        "deductions": doc["deductions"],
        "fact_status": doc["fact_status"],
        "income_completeness": doc["completeness"]["income_completeness"],
        "deduction_inventory_complete": doc["completeness"]["deduction_inventory_complete"],
        "screening": doc["screening"],
    }


def run_fuzz(count: int = 300, seed: int = 20261227, save_corpus: Path | None = None) -> dict[str, Any]:
    orch = Orchestrator()
    rng = random.Random(seed)
    t0 = time.perf_counter()
    match = mismatch = not_modelled = 0
    mismatches: list[dict[str, Any]] = []
    hits_12l = hits_50l = hits_senior = hits_super = 0

    for i in range(count):
        doc = generate_case(rng, i)
        if doc["salary_by_employer"][0]["gross_salary_before_standard_deduction"] in ("1275000.00", "1275005.00", "1275010.00"):
            hits_12l += 1
        if doc["salary_by_employer"][0]["gross_salary_before_standard_deduction"] in ("5075000.00", "5075010.00", "5175000.00"):
            hits_50l += 1
        if doc["taxpayer"]["dob"] in ("1966-04-01", "1966-04-02"):
            hits_senior += 1
        if doc["taxpayer"]["dob"] in ("1946-04-01", "1946-04-02"):
            hits_super += 1

        eng = orch.asm_mod.run_golden_case(_to_golden_adapter(doc))
        asr = compute_independent(doc)
        regs = ["NEW", "OLD"] if doc["regime"] == "BOTH" else [doc["regime"]]
        row_nm = False
        row_mm = False
        for rg in regs:
            a = asr["by_regime"][rg]
            e = (eng.get("by_regime") or {}).get(rg)
            if a["status"] != "MODELLED" or eng.get("status") != "CALCULATED_UNAPPROVED" or not e:
                row_nm = True
                continue
            if str(a["annual_tax_before_credits"]) != str(e["total_tax"]) or str(a["rounded_total_income"]) != str(e["total_income_rounded"]):
                row_mm = True
                rec = {"index": i, "regime": rg, "doc": doc, "engine": e, "assurance": a}
                if len(mismatches) < 10:
                    mismatches.append(rec)
                if save_corpus is not None:
                    save_corpus.mkdir(parents=True, exist_ok=True)
                    h = hashlib.sha256(json.dumps(doc, sort_keys=True).encode("utf-8")).hexdigest()[:12]
                    (save_corpus / f"mismatch_{h}.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
        if row_mm:
            mismatch += 1
        elif row_nm:
            not_modelled += 1
        else:
            match += 1

    elapsed_s = round(time.perf_counter() - t0, 3)  # not money
    return {
        "seed": seed,
        "count": count,
        "match": match,
        "mismatch": mismatch,
        "not_modelled": not_modelled,
        "elapsed_s": elapsed_s,
        "boundary_hits": {"near_12l": hits_12l, "near_50l": hits_50l, "senior_edge": hits_senior, "super_senior_edge": hits_super},
        "mismatches": mismatches,
        "status": "NOT_REPRESENTATIVE",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Differential fuzzer: engine vs independent assurance calculator")
    ap.add_argument("--count", type=int, default=300)
    ap.add_argument("--long", action="store_true", help="Run 20000 cases")
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--save-corpus", type=Path, default=None)
    args = ap.parse_args(argv)
    n = 20000 if args.long else args.count  # not money
    rep = run_fuzz(count=n, seed=args.seed, save_corpus=args.save_corpus)
    print(json.dumps(rep, indent=2))
    return 0 if rep["mismatch"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
