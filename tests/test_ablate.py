import unittest
from pathlib import Path

from cutbench import ablate, model

HERE = Path(__file__).resolve().parent.parent
GOOD = model.load(str(HERE / "packs" / "good.json"))
LOOSE = model.load(str(HERE / "packs" / "loose.json"))


class GoodPackTest(unittest.TestCase):
    def test_passes_without_strict(self):
        led = ablate.evaluate(GOOD)
        self.assertFalse(led.failing())
        self.assertEqual(led.problems(), [])

    def test_every_rule_is_backed(self):
        led = ablate.evaluate(GOOD)
        self.assertEqual({s.status for s in led.stats.values()}, {"backed"})

    def test_perfect_confusion(self):
        led = ablate.evaluate(GOOD)
        self.assertEqual((led.tp, led.fp, led.fn, led.tn), (3, 0, 0, 3))
        self.assertEqual(led.fp_rate, 0.0)
        self.assertEqual(led.precision, 1.0)


class LoosePackTest(unittest.TestCase):
    def setUp(self):
        self.led = ablate.evaluate(LOOSE)

    def test_fails(self):
        self.assertTrue(self.led.failing())

    def test_noisy_rules_named(self):
        problems = "\n".join(self.led.problems())
        self.assertIn("R-popular", problems)
        self.assertIn("R-emoji", problems)

    def test_unproven_rule_named(self):
        self.assertIn("R-badge", "\n".join(self.led.problems()))

    def test_missed_drop_counted(self):
        self.assertEqual(self.led.fn, 1)
        self.assertIn("1 条该砍的没砍掉", "\n".join(self.led.problems()))

    def test_redundant_only_fails_in_strict(self):
        redundant = [s for s in self.led.stats.values() if s.status == "redundant"]
        self.assertTrue(redundant)
        self.assertNotIn("redundant", "\n".join(self.led.problems()))
        self.assertIn("redundant", "\n".join(self.led.problems(strict=True)))

    def test_higher_fp_budget_can_silence_noise(self):
        lenient = model.parse({
            "name": "lenient",
            "fp_budget": 0.0,
            "entries": LOOSE.entries and [
                {"id": e.id, "expect": e.expect, "signals": e.signals} for e in LOOSE.entries],
            "rules": [{"id": r.id, "penalty": r.penalty,
                       "fp_budget": 5,
                       "when": [{"field": c.field, "op": c.op, "value": c.value} for c in r.conditions]}
                      for r in LOOSE.rules],
        })
        self.assertFalse(any("noisy" in p for p in ablate.evaluate(lenient).problems()))


class AblationMathTest(unittest.TestCase):
    def _pack(self, penalties, expects):
        return model.parse({
            "threshold": 50,
            "entries": [{"id": f"e{i}", "expect": ex, "signals": {"x": 1 if ex == "drop" else 0}}
                        for i, ex in enumerate(expects)],
            "rules": [{"id": f"r{i}", "penalty": p,
                       "when": [{"field": "x", "op": "eq", "value": 1}]}
                      for i, p in enumerate(penalties)],
        })

    def test_two_rules_each_below_threshold_are_both_unique(self):
        led = ablate.evaluate(self._pack([30, 30], ["drop", "keep"]))
        self.assertEqual([led.stats["r0"].unique, led.stats["r1"].unique], [1, 1])
        self.assertEqual({s.status for s in led.stats.values()}, {"backed"})

    def test_covered_rule_is_redundant(self):
        # r0 单独就够砍，r1 只是锦上添花：摘 r1 判不了翻，r1 就是 redundant
        led = ablate.evaluate(self._pack([60, 30], ["drop", "keep"]))
        self.assertEqual([led.stats["r0"].unique, led.stats["r1"].unique], [1, 0])
        self.assertEqual(led.stats["r1"].status, "redundant")

    def test_two_decisive_rules_cover_each_other(self):
        led = ablate.evaluate(self._pack([60, 60], ["drop", "keep"]))
        self.assertEqual([led.stats["r0"].unique, led.stats["r1"].unique], [0, 0])

    def test_unique_only_counts_expected_drops(self):
        # 规则在 keep 条目上也命中，但那次不算 unique
        pack = model.parse({
            "threshold": 50,
            "entries": [{"id": "a", "expect": "drop", "signals": {"x": 1}},
                        {"id": "b", "expect": "keep", "signals": {"x": 1}},
                        {"id": "c", "expect": "keep", "signals": {"x": 0}}],
            "rules": [{"id": "r", "penalty": 60, "when": [{"field": "x", "op": "eq", "value": 1}]}],
        })
        led = ablate.evaluate(pack)
        self.assertEqual(led.stats["r"].unique, 1)
        self.assertEqual(led.stats["r"].fp, 1)
        self.assertEqual(led.stats["r"].status, "noisy")

    def test_missing_a_drop_shows_as_fn(self):
        led = ablate.evaluate(self._pack([10], ["drop", "keep"]))
        self.assertEqual(led.fn, 1)
        self.assertEqual(led.recall, 0.0)


class RenderTest(unittest.TestCase):
    def test_render_lists_every_rule_and_verdict(self):
        out = ablate.render(ablate.evaluate(LOOSE))
        for rid in ("R-popular", "R-badge", "R-license"):
            self.assertIn(rid, out)
        self.assertIn("=> FAIL", out)

    def test_good_render_passes(self):
        self.assertIn("=> PASS", ablate.render(ablate.evaluate(GOOD)))


if __name__ == "__main__":
    unittest.main()
