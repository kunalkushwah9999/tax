"""Mutation tests for ops/loadtest/ (plants >= 24 mutants in a temp copy)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

LT_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str]] = [
    ("M01_drop_capacity_guard", "assert_no_capacity_overclaim(json.dumps(rep, sort_keys=True))", "pass"),
    ("M02_disable_claim_regex", "m = CAPACITY_CLAIM_GUARD_RE.search(text)", "m = None"),
    ("M03_skip_note_guard", "if target_hardware_note is not None:\n        assert_no_capacity_overclaim(target_hardware_note)", "if False:\n        pass"),
    ("M04_drop_not_rep_default", 'status = "NOT_REPRESENTATIVE" if target_hardware_note is None else "TARGET_HARDWARE_MEASURED"', 'status = "TARGET_HARDWARE_MEASURED"'),
    ("M05_merge_429_into_errors", "elif not ok:", "if not ok or is_429:"),
    ("M06_drop_429_counter", "rl429_by_op[op] += 1", "pass"),
    ("M07_wrong_percentile_idx", "idx = min(len(sorted_vals) - 1, max(0, (len(sorted_vals) * pct + 99) // 100 - 1))", "idx = 0"),
    ("M08_break_localhost_detect", 'if host in ("127.0.0.1", "localhost", "::1"):', "if False:"),
    ("M09_drop_proc_missing_guard", "if not stat_path.is_file():", "if False:"),
    ("M10_drop_cpu_sum", "cpu_seconds = round((utime + stime) / max(1, ticks), 3)  # not money", "cpu_seconds = None"),
    ("M11_drop_rss_parse", "rss_kb = int(parts[1])", "rss_kb = 0"),
    ("M12_ignore_seed", "rng = random.Random(seed + wid)", "rng = random.Random()"),
    ("M13_ignore_stage_seed", "rng = random.Random(seed + (s_idx * 10007) + wid)", "rng = random.Random()"),
    ("M14_drop_stage_zero_check", "if conc <= 0 or secs <= 0:  # not money", "if False:  # not money"),
    ("M15_skip_non_json_guard", "except (UnicodeDecodeError, json.JSONDecodeError):", "except UnicodeDecodeError:"),
    ("M16_zero_err_rate_always", "err_rate = round(total_errors / total_requests, 6) if total_requests else 0.0  # not money", "err_rate = 0.0  # not money"),
    ("M17_drop_cpuinfo_parse", "if cpuinfo.is_file():", "if False:"),
    ("M18_drop_meminfo_parse", "if meminfo.is_file():", "if False:"),
    ("M19_break_p99_key", '"p99_ms": _percentile(s_vals, 99),', '"p99_ms": 0,'),
    ("M20_break_anon_path", '"/api/v1/compute"', '"/api/v1/broken_compute"'),
    ("M21_break_list_path", '"/api/v1/returns?limit=10"', '"/api/v1/wrong_returns"'),
    ("M22_drop_ramp_stages_loop", "if ramp_stages:", "if False:"),
    ("M23_drop_tool_version", 'TOOL_VERSION = "1.1.0"', 'TOOL_VERSION = ""'),
    ("M24_break_disclaimer_not_rep", '"Synthetic loopback/non-target measurement only (NOT_REPRESENTATIVE); never asserts user capacity."', '"Synthetic loopback measurement only."'),
]


def main() -> int:
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []

    env = dict(os.environ)
    # Keep standalone real-server test snappy (~0.25s) per mutant while full 10s runs cleanly in direct unittest
    env["TAXDESK_LOADTEST_SELFTEST_S"] = "0.25"

    with tempfile.TemporaryDirectory() as td:
        tmp_root = Path(td) / "loadtest"
        shutil.copytree(LT_DIR, tmp_root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        test_copy = tmp_root / "test_loadtest.py"
        target = tmp_root / "load_runner.py"

        for mid, old, new in MUTATIONS:
            orig = target.read_text(encoding="utf-8")
            assert old in orig, f"{mid}: snippet not found in load_runner.py"
            target.write_text(orig.replace(old, new, 1), encoding="utf-8", newline="\n")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", "-B", str(test_copy)],
                    cwd=str(tmp_root),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode != 0:
                    killed += 1
                else:
                    survived.append(mid)
            finally:
                target.write_text(orig, encoding="utf-8", newline="\n")

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print("SURVIVED:", ", ".join(survived))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
