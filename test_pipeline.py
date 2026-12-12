import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pipeline import ROOT, run


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"

    def tearDown(self):
        self.tmp.cleanup()

    def sample(self):
        return run(self.db, ROOT / "transactions.csv", ROOT / "settlements.csv")

    def test_reconciliation_outcomes_and_integer_money(self):
        metrics, rows = self.sample()
        self.assertEqual(metrics, {"new_events": 14, "duplicate_events": 1,
                                   "rejected_events": 3, "reconciliation_rows": 6})
        statuses = {r["transaction_id"]: r["status"] for r in rows}
        self.assertEqual(statuses, {"TX100": "MATCHED", "TX101": "MATCHED",
                                   "TX102": "AMOUNT_MISMATCH", "TX103": "MISSING_SETTLEMENT",
                                   "TX104": "CURRENCY_MISMATCH", "TX200": "MISSING_TRANSACTION"})
        discrepancy = next(r for r in rows if r["transaction_id"] == "TX102")
        self.assertEqual(discrepancy["difference_cents"], -250)

    def test_replay_does_not_duplicate_data(self):
        _, before = self.sample()
        metrics, after = self.sample()
        self.assertEqual(before, after)
        self.assertEqual(metrics["new_events"], 0)
        self.assertEqual(metrics["duplicate_events"], 15)

    def test_late_correction_updates_current_state(self):
        self.sample()
        path = Path(self.tmp.name) / "correction.csv"
        path.write_text("transaction_id,updated_at,amount,currency\nTX102,2026-12-12T18:00:00Z,32.50,USD\n")
        _, rows = run(self.db, ROOT / "transactions.csv", path)
        self.assertEqual(next(r for r in rows if r["transaction_id"] == "TX102")["status"], "MATCHED")

    def test_invalid_header_rolls_back_both_feeds(self):
        broken = Path(self.tmp.name) / "bad.csv"
        broken.write_text("bad_header\n1\n")
        with self.assertRaises(ValueError):
            run(self.db, ROOT / "transactions.csv", broken)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM raw_event").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
