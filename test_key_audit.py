import unittest
import portal


class AuditTest(unittest.TestCase):
    def test_scope_and_retries(self):
        row = dict(batch="A", id="01", value=0)
        rows = [row, row.copy(), dict(row, batch="B"), dict(row, value=2),
                dict(row, id=" "), dict(row, id=None), dict(row, id=0)]
        hits = portal.inspect_keys(rows, ["batch", "id"])
        self.assertEqual([x["record"] for x in hits], [2, 4, 5, 6])
        self.assertEqual([x["issue"] for x in hits],
                         ["Replay", "Conflict", "Missing key", "Missing key"])
        self.assertEqual(hits[1]["fields"], "value")
        self.assertEqual(hits[1]["first_seen"], 1)

    def test_isolated_lab(self):
        app = portal.project("Test", "", "#000", "fixture", {"data": portal.page("Data", "")})
        portal.add_audit(app, "data", ["id"])
        self.assertEqual(app["pages"]["data"]["rows"], [])
        self.assertEqual(app["pages"]["audit"]["rows"], [])
        _, _, result = portal.visible(app, {"page":"lab", "f_issue":"Conflict"})
        self.assertEqual(len(result), 1)
        self.assertIn("Replay lab", portal.render(app, {"page":"lab"}))


if __name__ == "__main__":
    unittest.main()
