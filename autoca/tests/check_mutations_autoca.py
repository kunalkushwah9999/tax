"""Real 24-mutant H14 adversarial verification harness for AutoCA backend modules (stdlib only)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

AUTOCA_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = AUTOCA_DIR.parent

MUTANTS: list[tuple[str, str, str, str]] = [
    ("M01_formula_inj", "backend/importers.py", 'if s and s[0] in ("=", "+", "-", "@", "\\t", "\\r"):', "if False:"),
    ("M02_grandfather_off", "backend/importers.py", "eff_cost = max(buy_val, min(fmv_2018_total, sell_val))", "eff_cost = buy_val"),
    ("M03_fno_turnover", "backend/importers.py", "fno_turnover += abs(pnl)", "fno_turnover += pnl"),
    ("M04_equity_lt_days", "backend/importers.py", "is_lt = _is_long_term_holding(buy_dt, sell_dt, 12 if is_equity else 24)", "is_lt = _is_long_term_holding(buy_dt, sell_dt, 24)"),
    ("M05_unmatched_sell_warn", "backend/importers.py", 'warnings.append(f"Unmatched SELL quantity', "pass #"),
    ("M06_ais_under_report", "backend/intelligence.py", 'status = "UNDER_REPORTED"\n            risk = "HIGH"\n            high_risk += 1', 'status = "MATCH"\n            risk = "LOW"'),
    ("M07_notice_2l_escalate", "backend/intelligence.py", 'ca_req = bool(book["ca_required"]) or demand >= Decimal("200000.00")', 'ca_req = bool(book["ca_required"])'),
    ("M08_dup_key_bypass", "backend/intelligence.py", 'if k in out:\n                raise ValueError(f"Duplicate JSON key: {k!r}")', "if False:\n                pass"),
    ("M09_float_literal_allow", "backend/intelligence.py", 'raise ValueError(f"Numeric float literal not allowed for money safety: {tok!r}")', "return Decimal(tok)"),
    ("M10_belated_opt_leak", "backend/intelligence.py", "if ro is not None and not is_belated and", "if ro is not None and"),
    ("M11_adv_senior_exempt", "backend/planners.py", 'if is_resident and age_cat in ("SENIOR", "SUPER_SENIOR") and not has_any_biz:', "if False:"),
    ("M12_44ada_single_inst", "backend/planners.py", "if only_presumptive:", "if False:"),
    ("M13_itr_fake_claim", "backend/planners.py", '"filing_ready": False,', '"filing_ready": True,'),
    ("M14_lockout_bypass", "backend/store_v3.py", "lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0", "lock_until = 0"),
    ("M15_etm_mac_bypass", "backend/store_v3.py", "if not hmac.compare_digest(tag, exp_tag):", "if False:"),
    ("M16_cross_tenant_get", "backend/store_v3.py", 'WHERE tenant_id = ? AND id = ?", (tenant_id, client_id)', 'WHERE ? IS NOT NULL AND id = ?", (tenant_id, client_id)'),
    ("M17_audit_hash_skip", "backend/store_v3.py", 'calc = hashlib.sha256(raw).hexdigest()', 'calc = str(r["hash"])'),
    ("M18_csrf_bypass", "backend/server.py", 'if src == "cookie" and self.command in ("POST", "PUT", "PATCH", "DELETE"):', "if False:"),
    ("M19_te_smuggle_allow", "backend/server.py", 'if self.headers.get_all("Transfer-Encoding"):', "if False:"),
    ("M20_xss_escape_off", "backend/export_html.py", 'return html.escape("" if val is None else str(val), quote=True)', 'return "" if val is None else str(val)'),
    ("M21_g30_ded_suppress", "backend/verifier.py", 'if classification.get("deduction_inventory_incomplete"):', "if False:"),
    ("M22_demerger_ratio", "backend/importers.py", 'if ratio_pct <= ZERO or ratio_pct >= Decimal("100"):', "if False:"),
    ("M23_inv01_dual_tax", "backend/gst_engine.py", "if ig > ZERO and (cg > ZERO or sg > ZERO):", "if False:"),
    ("M24_tds_fvu_overalloc", "backend/gst_engine.py", "if challan_used.get(ck, ZERO) > dep:", "if False:"),
]

FIRST_FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)


def _make_sandbox(tmp_root: Path, tag: str) -> Path:
    base = tmp_root / tag
    base.mkdir()
    for ro_dir in ("taxdesk", "rulepacks", "integration", "contrib", "web", "services", "docs", ".github"):
        if (REPO_ROOT / ro_dir).exists():
            (base / ro_dir).symlink_to(REPO_ROOT / ro_dir)
    shutil.copytree(AUTOCA_DIR, base / "autoca")
    return base


def _run_suite(work_root: Path, *, show_err: bool = False) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(work_root / "autoca" / "tests"), "-p", "test*.py"],
        cwd=str(work_root),
        capture_output=True,
        text=True,
        timeout=60,
    )
    out = (proc.stderr or "") + "\n" + (proc.stdout or "")
    if show_err and proc.returncode != 0:
        print(out[-2500:], file=sys.stderr)
    return proc.returncode == 0, out


def _run_one_mutant(spec: tuple[str, str, str, str]) -> tuple[str, str, str]:
    mid, rel, target, repl = spec
    with tempfile.TemporaryDirectory() as tmp:
        base = _make_sandbox(Path(tmp), "repo")
        fpath = base / "autoca" / rel
        orig = fpath.read_text(encoding="utf-8")
        if target not in orig:
            return mid, "PATCH_ERROR", ""
        fpath.write_text(orig.replace(target, repl, 1), encoding="utf-8")
        ok, out = _run_suite(base)
        if ok:
            return mid, "SURVIVED", ""
        m = FIRST_FAIL_RE.search(out)
        return mid, "KILLED", (m.group(1) if m else "exit_nonzero")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        base = _make_sandbox(Path(tmp), "base")
        ok_base, _ = _run_suite(base, show_err=True)
        if not ok_base:
            print("BASELINE FAILED — aborting mutation run", file=sys.stderr)
            return 2
        print("BASELINE: PASS", flush=True)

        # NOOP control mutant must survive
        fp_noop = base / "autoca" / "backend" / "importers.py"
        orig_noop = fp_noop.read_text(encoding="utf-8")
        fp_noop.write_text(orig_noop + "\n# noop\n", encoding="utf-8")
        ok_noop, _ = _run_suite(base)
        fp_noop.write_text(orig_noop, encoding="utf-8")
        if not ok_noop:
            print("NOOP FAILED — harness broken", file=sys.stderr)
            return 2
        print("NOOP: SURVIVED (expected)", flush=True)

    killed = 0
    survived: list[str] = []
    patch_errors: list[str] = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for mid, status, killer in ex.map(_run_one_mutant, MUTANTS):
            if status == "KILLED":
                killed += 1
                print(f"KILLED {mid} by {killer}", flush=True)
            elif status == "SURVIVED":
                survived.append(mid)
                print(f"SURVIVED {mid}", flush=True)
            else:
                patch_errors.append(mid)
                print(f"PATCH_ERROR {mid}", flush=True)

    print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
    print(json.dumps({"planted": len(MUTANTS), "killed": killed, "survived": survived, "patch_errors": patch_errors}, indent=2))
    return 0 if (killed == len(MUTANTS) and not survived and not patch_errors) else 1


if __name__ == "__main__":
    raise SystemExit(main())
