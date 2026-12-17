"""Boundary cases for Settlement exposure."""
import unittest
import portal


class DecisionTests(unittest.TestCase):
    def test_empty_snapshot(self):
        self.assertEqual(list(portal.decision_rows([])), [])

    def test_boundary_and_render(self):
        rows = [dict(status="AMOUNT_MISMATCH", transaction_currency="USD", difference_cents=d) for d in [-50,50]] + [dict(status="CURRENCY_MISMATCH")]
        result = list(portal.decision_rows(rows))
        self.assertEqual(result[0]["net_gap_cents"], 0)
        self.assertEqual(result[0]["gross_gap_cents"], 100)
        app = portal.project("Test", "", "#000", "fixture", {
            "records": portal.page("Source", "", rows=rows)})
        portal.add_analysis(app)
        self.assertIn("Settlement exposure", portal.render(app, {"page":"analysis"}))


if __name__ == "__main__":
    unittest.main()
