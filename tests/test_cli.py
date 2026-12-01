import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cutbench import cli

HERE = Path(__file__).resolve().parent.parent
GOOD = str(HERE / "packs" / "good.json")
LOOSE = str(HERE / "packs" / "loose.json")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


class RunTest(unittest.TestCase):
    def test_good_pack_exits_zero(self):
        code, out, _ = run("run", GOOD)
        self.assertEqual(code, 0)
        self.assertIn("=> PASS", out)

    def test_loose_pack_exits_one(self):
        code, out, _ = run("run", LOOSE)
        self.assertEqual(code, 1)
        self.assertIn("=> FAIL", out)

    def test_strict_marks_redundant(self):
        code, out, _ = run("run", LOOSE, "--strict")
        self.assertEqual(code, 1)
        self.assertIn("(strict)", out)

    def test_json_is_parseable_and_carries_status(self):
        code, out, _ = run("run", LOOSE, "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        statuses = {r["id"]: r["status"] for r in data["rules"]}
        self.assertEqual(statuses["R-popular"], "noisy")
        self.assertEqual(statuses["R-badge"], "unproven")
        self.assertAlmostEqual(data["fp_rate"], 1.0)

    def test_rule_view_explains_flips(self):
        code, out, _ = run("run", GOOD, "--rule", "R-license")
        self.assertEqual(code, 0)
        self.assertIn("单独靠它才砍掉=是", out)
        self.assertIn("无许可", out)

    def test_unknown_rule_exits_two(self):
        code, _, err = run("run", GOOD, "--rule", "R-nope")
        self.assertEqual(code, 2)
        self.assertIn("没有规则", err)

    def test_missing_pack_exits_two(self):
        code, _, err = run("run", "nope.json")
        self.assertEqual(code, 2)
        self.assertIn("pack 读不了", err)

    def test_malformed_pack_exits_two(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            fh.write('{"entries": [], "rules": []}')
            name = fh.name
        code, _, err = run("run", name)
        self.assertEqual(code, 2)
        self.assertIn("没有条目", err)


if __name__ == "__main__":
    unittest.main()
