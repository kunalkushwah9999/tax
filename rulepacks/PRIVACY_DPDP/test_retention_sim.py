"""WP B07 synthetic retention sweeper simulation with hash-chained audit check."""
from __future__ import annotations

from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import unittest

PACK_DIR = Path(__file__).resolve().parent


def _hash_event(prev: str, payload: dict) -> str:
    raw = prev + "|" + json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_retention_sweep(records: list[dict], rules_by_class: dict[str, int], as_of: date) -> tuple[list[dict], list[str], list[dict]]:
    kept: list[dict] = []
    deleted_ids: list[str] = []
    chain: list[dict] = []
    prev = "0" * 64
    for rec in records:
        if rec.get("legal_hold"):
            kept.append(rec)
            continue
        days = rules_by_class[rec["data_class"]]
        age = (as_of - date.fromisoformat(rec["created_on"])).days
        if age >= days:
            deleted_ids.append(rec["id"])
            ev = {"action": "DELETE", "data_class": rec["data_class"], "record_id": rec["id"], "as_of": as_of.isoformat()}
            h = _hash_event(prev, ev)
            chain.append({"event": ev, "prev": prev, "hash": h})
            prev = h
        else:
            kept.append(rec)
    return kept, deleted_ids, chain


def verify_chain(chain: list[dict]) -> bool:
    prev = "0" * 64
    for entry in chain:
        if entry["prev"] != prev:
            return False
        if _hash_event(prev, entry["event"]) != entry["hash"]:
            return False
        prev = entry["hash"]
    return True


class TestRetentionSweeperSimulation(unittest.TestCase):
    def test_one_year_synthetic_records_and_audit_chain(self) -> None:
        sched = json.loads((PACK_DIR / "retention_schedule.json").read_text(encoding="utf-8"))
        self.assertIn("classes", sched)
        # Engineering simulation bounds (explicitly synthetic test periods, not legal assertions)
        short_days = 30
        long_days = 365
        rules = {"TEMP_SESSION": short_days, "TAX_WORKING": long_days}
        start = date(2026, 1, 1)
        records = []
        for idx in range(12):
            created = start + timedelta(days=idx * 30)
            records.append({"id": f"sess-{idx}", "data_class": "TEMP_SESSION", "created_on": created.isoformat(), "legal_hold": False})
            records.append({"id": f"work-{idx}", "data_class": "TAX_WORKING", "created_on": created.isoformat(), "legal_hold": idx == 0})
        as_of = date(2027, 1, 1)
        kept, deleted, chain = run_retention_sweep(records, rules, as_of)
        # 11 of 12 sessions >= 30 days old deleted (idx=11 created 2026-11-27 is 35d -> deleted too => all 12!)
        self.assertEqual(len([d for d in deleted if d.startswith("sess-")]), 12)
        # work-0 is on legal hold so kept even though 365 days old; work-1..11 < 365 days old so kept
        self.assertEqual([d for d in deleted if d.startswith("work-")], [])
        self.assertEqual(len(kept), 12)
        self.assertTrue(verify_chain(chain))
        # Tamper detection
        tampered = json.loads(json.dumps(chain))
        tampered[0]["event"]["record_id"] = "sess-999"
        self.assertFalse(verify_chain(tampered))


if __name__ == "__main__":
    unittest.main()
