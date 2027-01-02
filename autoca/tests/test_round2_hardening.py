"""Round 2 hardening regression tests: reversed-order FIFO, CAS section-number guard, multi-process job dedup."""
from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.doc_parser import parse_cas_text  # noqa: E402
from autoca.backend.importers import parse_broker_pnl_csv  # noqa: E402
from autoca.backend.jobs_v8 import DurableJobQueue  # noqa: E402


class TestRound2Hardening(unittest.TestCase):
    def test_fifo_same_day_sell_before_buy_in_csv(self) -> None:
        # Newest-first broker export: SELL appears before BUY on the exact same trade_date.
        csv_text = (
            "trade_date,symbol,side,quantity,price,asset_type,stt_paid\n"
            "2025-10-15,TCS,SELL,10,4100.00,EQUITY,true\n"
            "2025-10-15,TCS,BUY,10,4000.00,EQUITY,true\n"
        )
        res = parse_broker_pnl_csv(csv_text)
        self.assertEqual(res["lots_matched"], 1)
        self.assertEqual(res["business"]["speculative_net_profit"], "1000.00")
        self.assertFalse(any("Unmatched SELL" in w for w in res["warnings"]))

    def test_cas_parser_never_treats_section_numbers_as_money(self) -> None:
        sample = (
            "STCG Equity u/s 111A — nil\n"
            "LTCG Equity u/s 112A N/A\n"
            "LTCG Debt u/s 112 -\n"
            "TDS u/s 194A — nil\n"
            "Dividend IDCW 1,250.50\n"
        )
        parsed = parse_cas_text(sample)
        self.assertIsNone(parsed["capital_gains"]["stcg_111a"])
        self.assertIsNone(parsed["capital_gains"]["ltcg_112a"])
        self.assertIsNone(parsed["capital_gains"]["ltcg_112_no_index"])
        self.assertIsNone(parsed["credits"]["tds"])
        self.assertEqual(parsed["other_sources"]["dividends"], "1250.50")

    def test_job_queue_dedup_recovers_from_integrity_error_race(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = str(Path(td) / "jobs.db")
            c1 = sqlite3.connect(db, check_same_thread=False, isolation_level=None)
            c1.row_factory = sqlite3.Row
            c2 = sqlite3.connect(db, check_same_thread=False, isolation_level=None)
            c2.row_factory = sqlite3.Row
            try:
                q1 = DurableJobQueue(c1, threading.Lock())
                q2 = DurableJobQueue(c2, threading.Lock())
                j1 = q1.enqueue("ten_race", "AUDIT", {}, dedup_key="daily-2027-01-02")
                self.assertFalse(j1["deduplicated"])
                j2 = q2.enqueue("ten_race", "AUDIT", {}, dedup_key="daily-2027-01-02")
                self.assertTrue(j2["deduplicated"])
                self.assertEqual(j2["id"], j1["id"])
            finally:
                c1.close()
                c2.close()

    def test_checkout_theme_matches_obsidian_indigo(self) -> None:
        app_js = (REPO_ROOT / "autoca" / "web" / "src" / "app.js").read_text(encoding="utf-8")
        self.assertIn('theme: { color: "#4f46e5" }', app_js)
        self.assertNotIn('theme: { color: "#1d4ed8" }', app_js)


if __name__ == "__main__":
    unittest.main()
