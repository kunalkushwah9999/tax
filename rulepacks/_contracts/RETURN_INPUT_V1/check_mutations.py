"""Mutation suite for RETURN_INPUT_V1 contract validator and schema guards."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

MUTANTS: list[tuple[str, str, str, str, str]] = [
    ("M01", "reference_model.py", 'if doc.get("return_input_version") != VERSION:', "if False:", "ignore return_input_version check"),
    ("M02", "reference_model.py", 'if key not in allowed:', "if False:", "allow unknown keys"),
    ("M03", "reference_model.py", 'if key not in obj:', "if False:", "ignore missing required keys"),
    ("M04", "reference_model.py", 'if not _MONEY_RE.fullmatch(value):', 'if not _MONEY_RE.match(value):', "allow trailing newline in money"),
    ("M05", "reference_model.py", "if isinstance(value, _ParsedFloat) or not isinstance(value, str):", "if False:", "skip non-str and _ParsedFloat money guard"),
    ("M06", "reference_model.py", "if text.startswith(_UTF8_BOM):", "if False:", "accept UTF-8 BOM"),
    ("M07", "reference_model.py", 'if value.startswith("-"):', "if False:", "skip negative money check"),
    ("M08", "reference_model.py", "if allow_null:", "if True:", "allow null even when block CONFIRMED"),
    ("M09", "reference_model.py", 'if doc.get("regime") not in REGIMES:', "if False:", "ignore invalid regime enum"),
    ("M10", "reference_model.py", 'if ty is not None:', "if False:", "allow tax_year under ITA_1961"),
    ("M11", "reference_model.py", 'if ay_yr != fy_yr + 1:', "if False:", "ignore AY = FY + 1 period check"),
    ("M12", "reference_model.py", "if dob > period_end:", "if False:", "allow dob after period end"),
    ("M13", "reference_model.py", "threshold_day = birthday - timedelta(days=1) if PRECEDING_DAY else birthday", "threshold_day = birthday", "drop preceding-day age boundary rule"),
    ("M14", "reference_model.py", 'elif emp_id in seen_ids:', "elif False:", "allow duplicate employer IDs"),
    ("M15", "reference_model.py", 'elif pid in seen_ids:', "elif False:", "allow duplicate property IDs"),
    ("M16", "reference_model.py", 'if pct_val <= 0 or pct_val > OWNERSHIP_MAX:', 'if pct_val < 0:', "allow ownership_share_percent 0 or > 100"),
    ("M17", "reference_model.py", 'if rent is not None and unreal is not None and unreal > rent:', "if False:", "allow unrealised_rent exceeding rent"),
    ("M18", "reference_model.py", 'if ptype in ("SELF_OCCUPIED", "DEEMED_LET_OUT") and rent is not None and rent > 0:', "if False:", "allow positive rent on self-occupied house"),
    ("M19", "reference_model.py", 'if ptype == "DEEMED_LET_OUT" and isinstance(vac, int) and not isinstance(vac, bool) and vac != 0:', "if False:", "allow vacancy on DEEMED_LET_OUT"),
    ("M20", "reference_model.py", 'if sav is not None and os_sav is not None and os_sav != sav:', "if False:", "skip interest vs other_sources savings cross-check"),
    ("M21", "reference_model.py", 'if amt is not None and s1b is not None and amt != s1b:', "if False:", "skip 80CCD_1B summary vs claims cross-check"),
    ("M22", "reference_model.py", 'if fdate is not None and ddate is not None and fdate > ddate and rtype == "ORIGINAL":', "if False:", "allow ORIGINAL return after due date"),
    ("M23", "reference_model.py", 'if rtype == "BELATED":', "if False:", "suppress R16 belated warning"),
    ("M24", "reference_model.py", "if k in seen:", "if False:", "allow duplicate JSON keys"),
    ("M25", "reference_model.py", 'raise PackInputError("JSON_NONFINITE", "$", f"non-finite JSON constant \'{name}\'")', "return 0", "accept NaN/Infinity JSON constants"),
    ("M26", "reference_model.py", 'if nid in ancestors:', "if False:", "disable cyclic object detection"),
    ("M27", "reference_model.py", 'if not isinstance(doc, dict):', "if False:", "allow non-object in compute()"),
    ("M28", "reference_model.py", '"filing_ready": False,', '"filing_ready": True,', "flip filing_ready claim flag to True"),
    ("M29", "reference_model.py", '_MONEY_RE = re.compile(_PARAMS["money_pattern"])', r'_MONEY_RE = re.compile(r"^\d+\.\d{2}$")', "allow leading zeros, Unicode digits, and >15 int digits"),
]


def _run_suite(pack_copy: Path) -> tuple[bool, str]:
    repo_root = HERE.parents[2]
    run_cwd = repo_root if (repo_root / "taxdesk" / "golden_cases_v0.json").exists() else pack_copy.parent
    cmd = [sys.executable, "-I", "-B", "-m", "unittest", "discover", "--failfast", "-s", str(pack_copy), "-p", "test*.py"]
    proc = subprocess.run(cmd, cwd=str(run_cwd), capture_output=True, text=True, timeout=60)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run mutation suite for RETURN_INPUT_V1.")
    parser.add_argument("--out", default=None, help="Optional JSON output path outside repo")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="ri_v1_mut_") as td:
        tmp = Path(td)
        base_copy = tmp / "RETURN_INPUT_V1"
        shutil.copytree(HERE, base_copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "MANIFEST.sha256"))
        ok_base, base_out = _run_suite(base_copy)
        if not ok_base:
            print("BASELINE FAILED:\n" + base_out)
            return 1

        src = (base_copy / "reference_model.py").read_text(encoding="utf-8")
        invalid: list[str] = []
        for mid, _, old, new, _ in MUTANTS:
            cnt = src.count(old)
            if cnt != 1 or old == new:
                invalid.append(f"{mid}(count={cnt})")
        if invalid:
            print("INVALID MUTANTS:", ", ".join(invalid))
            return 1

        killed = 0
        survivors: list[str] = []
        details: list[dict[str, str]] = []
        for idx, (mid, rel, old, new, desc) in enumerate(MUTANTS):
            m_copy = tmp / f"m_{idx}" / "RETURN_INPUT_V1"
            shutil.copytree(base_copy, m_copy)
            with open(m_copy / rel, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(src.replace(old, new, 1))
            passed, _ = _run_suite(m_copy)
            if passed:
                survivors.append(f"{mid} ({desc})")
                details.append({"id": mid, "desc": desc, "status": "SURVIVED"})
            else:
                killed += 1
                details.append({"id": mid, "desc": desc, "status": "KILLED"})

    print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
    if survivors:
        print("SURVIVORS:", ", ".join(survivors))
    if args.out:
        out_p = Path(args.out).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with open(out_p, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"planted": len(MUTANTS), "killed": killed, "survivors": survivors, "mutants": details}, fh, indent=2)
    return 0 if not survivors else 1


if __name__ == "__main__":
    sys.exit(main())
