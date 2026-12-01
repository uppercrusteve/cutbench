import json
import unittest
from pathlib import Path

from cutbench import model

HERE = Path(__file__).resolve().parent.parent
GOOD = HERE / "packs" / "good.json"


class ConditionTest(unittest.TestCase):
    def test_every_operator(self):
        entry = {"license": "MIT", "stars": 7, "desc": "a html scraper"}
        cases = [
            ("eq", "MIT", True), ("eq", "GPL", False),
            ("ne", "GPL", True), ("ne", "MIT", False),
            ("in", ["MIT", "ISC"], True), ("in", ["GPL"], False),
            ("nin", ["GPL"], True), ("nin", ["MIT"], False),
            ("lt", 10, True), ("lt", 3, False),
            ("lte", 7, True), ("lte", 6, False),
            ("gt", 3, True), ("gt", 70, False),
            ("gte", 7, True), ("gte", 8, False),
            ("contains", "scraper", True), ("contains", "pdf", False),
            ("matches", r"^a .*scraper$", True), ("matches", r"^b", False),
        ]
        for op, value, want in cases:
            got = model.Condition("license" if op in ("eq", "ne", "in", "nin") else
                                  "stars" if op in ("lt", "lte", "gt", "gte") else "desc", op, value)
            self.assertIs(got.test(entry), want, f"{op} {value!r}")

    def test_exists_missing_ignore_value(self):
        self.assertTrue(model.Condition("x", "exists").test({"x": 1}))
        self.assertTrue(model.Condition("x", "missing").test({}))
        self.assertFalse(model.Condition("x", "exists").test({}))

    def test_absent_field_is_false_not_crash(self):
        self.assertFalse(model.Condition("nope", "gt", 3).test({}))

    def test_unknown_op_rejected_at_load(self):
        with self.assertRaises(model.PackError):
            model.parse({"entries": [{"id": "a", "expect": "keep", "signals": {}}],
                         "rules": [{"id": "r", "when": [{"field": "x", "op": "weird", "value": 1}]}]})


class LoadTest(unittest.TestCase):
    def test_good_pack_parses(self):
        pack = model.load(str(GOOD))
        self.assertEqual(len(pack.entries), 6)
        self.assertEqual(pack.threshold, 50)
        self.assertEqual(pack.entries[0].expect, "drop")

    def test_bad_json_reports_path(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            fh.write("{oops")
            name = fh.name
        with self.assertRaises(model.PackError) as ctx:
            model.load(name)
        self.assertIn(name, str(ctx.exception))

    def test_missing_file_raises_oserror(self):
        with self.assertRaises(OSError):
            model.load("does-not-exist.json")

    def _base(self, **over):
        raw = {
            "entries": [{"id": "a", "expect": "drop", "signals": {"x": 1}},
                        {"id": "b", "expect": "keep", "signals": {"x": 0}}],
            "rules": [{"id": "r", "when": [{"field": "x", "op": "eq", "value": 1}]}],
        }
        raw.update(over)
        return raw

    def test_missing_id(self):
        with self.assertRaises(model.PackError):
            model.parse(self._base(entries=[{"expect": "drop", "signals": {}},
                                            {"id": "b", "expect": "keep", "signals": {}}]))

    def test_bad_expect(self):
        with self.assertRaises(model.PackError):
            model.parse(self._base(entries=[{"id": "a", "expect": "maybe", "signals": {}},
                                            {"id": "b", "expect": "keep", "signals": {}}]))

    def test_duplicate_ids(self):
        with self.assertRaises(model.PackError):
            model.parse(self._base(rules=[{"id": "r", "when": [{"field": "x", "op": "exists"}]},
                                          {"id": "r", "when": [{"field": "x", "op": "exists"}]}]))

    def test_needs_both_expectations(self):
        with self.assertRaises(model.PackError):
            model.parse(self._base(entries=[{"id": "a", "expect": "drop", "signals": {}}]))
        with self.assertRaises(model.PackError):
            model.parse(self._base(entries=[{"id": "b", "expect": "keep", "signals": {}}]))

    def test_empty_rules_and_when(self):
        with self.assertRaises(model.PackError):
            model.parse(self._base(rules=[]))
        with self.assertRaises(model.PackError):
            model.parse(self._base(rules=[{"id": "r", "when": []}]))

    def test_rule_needs_all_conditions(self):
        r = model.Rule("r", 10, (model.Condition("x", "eq", 1), model.Condition("y", "eq", 2)))
        self.assertTrue(r.test({"x": 1, "y": 2}))
        self.assertFalse(r.test({"x": 1}))


if __name__ == "__main__":
    unittest.main()
