"""ADR-014 Stage B trigger evaluator & load-test result ingester (WP C14).

Refuses to drop NOT_REPRESENTATIVE unless --target-hardware-note explicitly
names a production/target VM class (never a dev laptop or sandbox).
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
from typing import Any

BUSY_RATE_THRESHOLD = Decimal("0.005")  # 0.5%
LOCK_WAIT_P95_MS_THRESHOLD = Decimal("100.0")
SUSTAINED_P95_MS_THRESHOLD = Decimal("300.0")


def evaluate_stage_b_triggers(metrics: dict[str, Any], *, hardware_note: str = "") -> dict[str, Any]:
    busy_rate = Decimal(str(metrics.get("sqlite_busy_rate", "0")))
    lock_wait_p95 = Decimal(str(metrics.get("lock_wait_p95_ms", "0")))
    sustained_p95 = Decimal(str(metrics.get("sustained_p95_ms", "0")))
    sustained_mins = int(metrics.get("sustained_duration_minutes", 0))

    fired: list[str] = []
    if busy_rate > BUSY_RATE_THRESHOLD:
        fired.append("SQLITE_BUSY_RATE_ABOVE_0_5_PCT")
    if lock_wait_p95 > LOCK_WAIT_P95_MS_THRESHOLD:
        fired.append("LOCK_WAIT_P95_ABOVE_100MS")
    if sustained_p95 > SUSTAINED_P95_MS_THRESHOLD and sustained_mins >= 5:
        fired.append("SUSTAINED_P95_ABOVE_300MS_5MIN")

    hn = hardware_note.strip()
    is_target = any(k in hn.lower() for k in ("oci ", "oracle vm", "prod-vm", "target-vm")) and "sandbox" not in hn.lower()
    return {
        "benchmark_label": "TARGET_VM_RECORDED" if is_target else "NOT_REPRESENTATIVE",
        "hardware_note": hn or "UNSPECIFIED_DEV_HOST",
        "triggers_fired": fired,
        "stage_b_recommended": bool(fired),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate ADR-014 Stage B triggers from loadtest JSON.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--target-hardware-note", default="")
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(evaluate_stage_b_triggers(data, hardware_note=args.target_hardware_note), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
