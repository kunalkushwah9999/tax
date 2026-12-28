"""Mutation self-check for CG_FY2526 (plants mutants on a temporary copy, never in place)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MODEL = "reference_model.py"
PARAMS = "params/FY2025-26.json"

MUTATIONS = [
    ("M01", "BROUGHT_FORWARD_UNSUPPORTED guard dropped", MODEL,
     'if (isinstance(bf, list) and len(bf) > 0) or (isinstance(bf, dict) and any(bf.values())):',
     'if False:'),
    ("M02", "Indexation allowed without eligible_for_indexation_option", MODEL,
     'if indexed_cost is not None and not elig_idx:',
     'if False:'),
    ("M03", "s.50AA deemed SHORT overridden to LONG", MODEL,
     'if r["deemed_short_50aa"]:\n            term = "SHORT"',
     'if r["deemed_short_50aa"]:\n            term = "LONG"'),
    ("M04", "STCL consumes LTCG before STCG", MODEL,
     '        # Step 1: STCL against STCG buckets first (preserving restricted LTCL for LTCG)\n        for b in st_seq:\n            if stcl_avail == ZERO:',
     '        # Step 1: STCL against STCG buckets first (preserving restricted LTCL for LTCG)\n        for b in lt_seq:\n            if stcl_avail == ZERO:'),
    ("M05", "LTCL allowed to consume STCG_111A", MODEL,
     '        # Step 2: LTCL against LTCG buckets only\n        for b in lt_seq:\n            if ltcl_avail == ZERO:',
     '        # Step 2: LTCL against LTCG buckets only\n        for b in st_seq:\n            if ltcl_avail == ZERO:'),
    ("M06", "STCL target guard dropped in Step 1", MODEL,
     '        for b in st_seq:\n            if stcl_avail == ZERO:\n                break\n            if b not in stcl_targets or rem_gain[b] == ZERO:',
     '        for b in st_seq:\n            if stcl_avail == ZERO:\n                break\n            if rem_gain[b] == ZERO:'),
    ("M07", "LTCL target guard dropped in Step 2", MODEL,
     '        for b in lt_seq:\n            if ltcl_avail == ZERO:\n                break\n            if b not in ltcl_targets or rem_gain[b] == ZERO:',
     '        for b in lt_seq:\n            if ltcl_avail == ZERO:\n                break\n            if rem_gain[b] == ZERO:'),
    ("M08", "112A exemption uses max instead of min", MODEL,
     '    if rd_112a_timing == "LOSS_BEFORE_112A_EXEMPTION":\n        ex_112a_used = min(rem_gain["LTCG_112A"], ex_112a_limit)',
     '    if rd_112a_timing == "LOSS_BEFORE_112A_EXEMPTION":\n        ex_112a_used = max(rem_gain["LTCG_112A"], ex_112a_limit)'),
    ("M09", "112A exemption not subtracted from LTCG_112A", MODEL,
     '    if rd_112a_timing == "LOSS_BEFORE_112A_EXEMPTION":\n        ex_112a_used = min(rem_gain["LTCG_112A"], ex_112a_limit)\n        rem_gain["LTCG_112A"] -= ex_112a_used',
     '    if rd_112a_timing == "LOSS_BEFORE_112A_EXEMPTION":\n        ex_112a_used = min(rem_gain["LTCG_112A"], ex_112a_limit)\n        rem_gain["LTCG_112A"] -= ZERO'),
    ("M10", "Gain formula adds cost instead of subtracting", MODEL,
     'gain = r["proceeds"] - eff_cost - r["expenses"]',
     'gain = r["proceeds"] + eff_cost - r["expenses"]'),
    ("M11", "Gain formula adds expenses instead of subtracting", MODEL,
     'gain = r["proceeds"] - eff_cost - r["expenses"]',
     'gain = r["proceeds"] - eff_cost + r["expenses"]'),
    ("M12", "STCG_111A routes even when stt_paid is False", MODEL,
     'if ac in c111a and r["stt_paid"]:',
     'if ac in c111a:'),
    ("M13", "LTCG_112A ignores explicit stt_paid_on_acquisition=False", MODEL,
     'elif r["stt_paid_on_acquisition"] is False:',
     'elif False:'),
    ("M14", "Notification 60/2018 flag ignored", MODEL,
     'if r["stt_paid_on_acquisition"] is True or r["stt_exempt_notification_60_2018"]:',
     'if r["stt_paid_on_acquisition"] is True:'),
    ("M15", "Holding period boundary > changed to >=", MODEL,
     'term = "LONG" if r["sale_date"] > cutoff else "SHORT"',
     'term = "LONG" if r["sale_date"] >= cutoff else "SHORT"'),
    ("M16", "Short-term indexation guard dropped", MODEL,
     'if r["indexed_cost"] is not None and term != "LONG":',
     'if False:'),
    ("M17", "STT excluded in expenses guard dropped", MODEL,
     'if rr["is_stt_excluded"] is False:',
     'if False:'),
    ("M18", "Historical row in_current_fy=false included in FY gains", MODEL,
     'if not r["in_current_fy"]:\n            warn("HISTORICAL_ROW_EXCLUDED"',
     'if False:\n            warn("HISTORICAL_ROW_EXCLUDED"'),
    ("M19", "Sale date outside FY guard dropped", MODEL,
     'if sale_dt > fy_end or (in_fy and sale_dt < fy_start):',
     'if False:'),
    ("M20", "ADR-011 alternative check disabled", MODEL,
     'if a_sig != p_sig:',
     'if False:'),
    ("M21", "Negative zero money accepted", MODEL,
     'if val == "-0.00" or re.fullmatch(r"-0(?:\\.0+)?", val):',
     'if False:'),
    ("M22", "Duplicate JSON keys accepted", MODEL,
     'if k in out:\n                raise PackBlockError("INPUT_DUPLICATE_KEY"',
     'if False:\n                raise PackBlockError("INPUT_DUPLICATE_KEY"'),
    ("M23", "Parameter L_112A_EXEMPTION_LIMIT mutated from 125000.00 to 100000.00", PARAMS,
     '"value": "125000.00",',
     '"value": "100000.00",'),
    ("M24", "Parameter L_HOLDING_MONTHS_LISTED_EQUITY mutated from 12 to 24", PARAMS,
     '"id": "L_HOLDING_MONTHS_LISTED_EQUITY",\n      "value": "12",',
     '"id": "L_HOLDING_MONTHS_LISTED_EQUITY",\n      "value": "24",'),
    ("M25", "Parameter RD-CG-02 default flipped to EXEMPTION_112A_BEFORE_LOSS", PARAMS,
     '"default": "LOSS_BEFORE_112A_EXEMPTION",\n      "alternative": "EXEMPTION_112A_BEFORE_LOSS",',
     '"default": "EXEMPTION_112A_BEFORE_LOSS",\n      "alternative": "LOSS_BEFORE_112A_EXEMPTION",'),
]


def _run_tests(pack_dir: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(pack_dir), "-p", "test*.py"],
        cwd=str(pack_dir),
        capture_output=True,
        text=True,
        timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "base"
        shutil.copytree(HERE, base, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        rc, out = _run_tests(base)
        if rc != 0:
            print("Baseline failed:", out, file=sys.stderr)
            return 2

        planted = 0
        killed = 0
        survivors: list[str] = []
        for mid, desc, rel_file, old, new in MUTATIONS:
            planted += 1
            mdir = Path(td) / mid
            shutil.copytree(HERE, mdir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            target = mdir / rel_file
            txt = target.read_text(encoding="utf-8")
            if txt.count(old) != 1:
                print(f"{mid} target match count {txt.count(old)} != 1 in {rel_file}", file=sys.stderr)
                return 2
            target.write_text(txt.replace(old, new, 1), encoding="utf-8", newline="\n")
            mrc, _ = _run_tests(mdir)
            if mrc != 0:
                killed += 1
            else:
                survivors.append(f"{mid}: {desc}")
        if survivors:
            for s in survivors:
                print(f"SURVIVED: {s}", file=sys.stderr)
        print(f"mutants planted: {planted}, killed: {killed}")
        return 0 if killed == planted else 1


if __name__ == "__main__":
    raise SystemExit(main())
