"""Hostile JSON & arithmetic fuzz harness compiled under AddressSanitizer + UndefinedBehaviorSanitizer."""
from __future__ import annotations

import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

AUTOCA_DIR = Path(__file__).resolve().parent.parent
CPP_DIR = AUTOCA_DIR / "cpp_engine"
SRC = CPP_DIR / "tax_engine.cpp"
PARAMS_FY = CPP_DIR / "params_fy2526.json"
PARAMS_TY = CPP_DIR / "params_ty2627.json"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        asan_bin = Path(tmp) / "tax_engine_asan"
        cmd = [
            "g++", "-std=c++20", "-O1", "-g",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-Wall", "-Wextra", "-Werror", "-pedantic", "-fno-exceptions",
            str(SRC), "-o", str(asan_bin),
        ]
        subprocess.run(cmd, check=True)

        # 1. Hostile raw strings (must never crash, leak, or trigger ASan/UBSan)
        hostile_lines = [
            "{}",
            "[]",
            "null",
            "42",
            "\"hello\"",
            "{bad",
            "{\"regime\":\"NEW\",\"regime\":\"OLD\"}",
            "{\"employers\":[{\"gross_salary\":123.45}]}",
            "{\"employers\":[{\"gross_salary\":1e9}]}",
            "{\"employers\":[{\"gross_salary\":\"00100.00\"}]}",
            "{\"employers\":[{\"gross_salary\":\"-0.00\"}]}",
            "{\"employers\":[{\"gross_salary\":\"99999999999999999.99\"}]}",
            "{\"employers\":[{\"gross_salary\":\"9999999999999999999999.99\"}]}",
            "{\"capital_gains\":{\"pre_2024_properties\":[{\"sale_price\":\"90000000000.00\",\"cost_actual\":\"1.00\",\"purchase_fy_start\":1800}]}}",
            "{\"capital_gains\":{\"buyback_proceeds\":\"5000000.00\",\"buyback_cost\":\"2000000.00\",\"buyback_is_ltcg\":true}}",
            "{\"credits\":{\"relief_89_1\":\"999999999.00\",\"ftc_form67\":\"999999999.00\",\"tcs\":\"50000.00\"}}",
            "{\"a\":" * 40 + "1" + "}" * 40,
            "\xef\xbb\xbf{}",
            "{\"s\":\"\\uD800\\u0041\"}",
            "{\"s\":\"\\uD83D\\uDE00\"}",
            "{\"s\":\"line\\nwith\\tcontrol\"}",
            "{\"x\":9999999999999999999999999999999}",
            "{\"taxpayer\":{\"dob\":\"invalid\"},\"filing\":{\"filing_date\":\"bad\",\"due_date\":\"bad\"}}",
            "{\"employers\":[{\"gross_salary\":\"1000000000.00\"}],\"other_sources\":{\"agricultural_income\":\"50000000.00\"}}",
            "{\"employers\":[{\"gross_salary\":\"50000000.00\"}],\"capital_gains\":{\"ltcg_112a\":\"50000000.00\",\"stcg_111a\":\"50000000.00\"}}",
        ]

        # 2. 300 randomized valid edge payloads (incl. extreme crore incomes, negative losses, buybacks, reliefs)
        rng = random.Random(20261224)
        for _ in range(300):
            obj = {
                "taxpayer": {
                    "dob": f"{rng.choice([1940,1946,1965,1967,1995])}-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}",
                    "residency": rng.choice(["ROR", "RNOR", "NON_RESIDENT"]),
                },
                "regime": rng.choice(["BOTH", "NEW", "OLD"]),
                "filing": {"return_type": rng.choice(["ORIGINAL", "BELATED", "REVISED"])},
                "employers": [{
                    "gross_salary": f"{rng.randint(0, 80_000_000)}.00",
                    "basic_plus_da": f"{rng.randint(0, 40_000_000)}.00",
                    "hra_received": f"{rng.randint(0, 10_000_000)}.00",
                    "rent_paid": f"{rng.randint(0, 10_000_000)}.00",
                    "employer_nps_80ccd2": f"{rng.randint(0, 5_000_000)}.00",
                }],
                "house_properties": [{
                    "type": rng.choice(["SELF_OCCUPIED", "LET_OUT"]),
                    "ownership_pct": rng.choice([0, 50, 100]),
                    "annual_rent": f"{rng.randint(0, 5_000_000)}.00",
                    "interest_paid": f"{rng.randint(0, 2_000_000)}.00",
                }],
                "capital_gains": {
                    "stcg_111a": f"{rng.randint(-500_000, 10_000_000)}.00",
                    "ltcg_112a": f"{rng.randint(-500_000, 20_000_000)}.00",
                    "vda_proceeds": f"{rng.randint(0, 2_000_000)}.00",
                    "vda_cost": f"{rng.randint(0, 2_000_000)}.00",
                    "buyback_proceeds": f"{rng.randint(0, 3_000_000)}.00",
                    "buyback_cost": f"{rng.randint(0, 3_000_000)}.00",
                    "buyback_is_ltcg": rng.choice([True, False]),
                    "pre_2024_properties": [{
                        "sale_price": f"{rng.randint(0, 30_000_000)}.00",
                        "cost_actual": f"{rng.randint(0, 15_000_000)}.00",
                        "purchase_fy_start": rng.randint(2001, 2024),
                    }],
                },
                "other_sources": {
                    "interest_savings": f"{rng.randint(0, 200_000)}.00",
                    "interest_deposits": f"{rng.randint(0, 500_000)}.00",
                    "dividends": f"{rng.randint(0, 5_000_000)}.00",
                    "agricultural_income": f"{rng.randint(0, 2_000_000)}.00",
                },
                "deductions": {
                    "80C": f"{rng.randint(0, 300_000)}.00",
                    "80D": f"{rng.randint(0, 80_000)}.00",
                    "80CCD_1B": f"{rng.randint(0, 100_000)}.00",
                },
                "credits": {
                    "tds": f"{rng.randint(0, 15_000_000)}.00",
                    "tcs": f"{rng.randint(0, 500_000)}.00",
                    "relief_89_1": f"{rng.randint(0, 200_000)}.00",
                    "ftc_form67": f"{rng.randint(0, 200_000)}.00",
                },
            }
            hostile_lines.append(json.dumps(obj, separators=(",", ":")))

        payload = ("\n".join(hostile_lines) + "\n").encode("latin-1")
        for pp in (PARAMS_FY, PARAMS_TY):
            proc = subprocess.run(
                [str(asan_bin), "--params", str(pp), "--daemon"],
                input=payload,
                capture_output=True,
                timeout=30,
            )
            stderr_s = proc.stderr.decode("utf-8", errors="replace")
            if proc.returncode != 0 or "AddressSanitizer" in stderr_s or "runtime error:" in stderr_s:
                print(f"ASAN/UBSAN FAILURE on {pp.name}: rc={proc.returncode}\n{stderr_s}", file=sys.stderr)
                return 1
            out_lines = [ln for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()]
            if len(out_lines) != len(hostile_lines):
                print(f"Line count mismatch: got {len(out_lines)} vs {len(hostile_lines)}", file=sys.stderr)
                return 1
            for i, ln in enumerate(out_lines):
                parsed = json.loads(ln)
                assert isinstance(parsed, dict) and "ok" in parsed, f"bad json at {i}"

        print(json.dumps({"ok": True, "asan_ubsan": "CLEAN", "inputs_per_period": len(hostile_lines), "periods_fuzzed": 2}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
