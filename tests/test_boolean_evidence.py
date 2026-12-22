"""Literal control evidence must stay opt-in, file-bound and out of coverage."""

import unittest

from lab.enterprise import boolean_evidence as flags


class BooleanTests(unittest.TestCase):
    def test_only_identifiers_in_valid_scope(self):
        source = """const draw = true, other = false; // untrusted note
const amount = 99;
const text = "hidden";
const local = () => { const inner = true; };
function render() {
    if (draw && amount) send(text, inner);
    if (!other) hide();
}"""
        for suffix in ("js", "ts", "mjs", "tsx", "jsx"):
            with self.subTest(suffix):
                result = flags.render("test." + suffix, source, 6, 6)
                self.assertIn("1|const draw = true", result)
                for value in ("amount", "hidden", "untrusted note", "inner", "other"):
                    self.assertNotIn(value, result)
                self.assertIn(
                    "other = false", flags.render("test." + suffix, source, 7, 7)
                )
                self.assertEqual(flags.render("test." + suffix, source, 1, 8), "")
        self.assertEqual(flags.render("test.css", source, 6, 6), "")

    def test_inline_scripts_are_independent(self):
        source = """<script src="a.js">const fromServer = false;</script>
<script>const elsewhere = false;</script>
<script>
  const feature = false;
  if (feature || elsewhere || fromServer) show();
</script>"""
        note = flags.render("test.html", source, 5, 5)
        self.assertIn("4|const feature = false", note)
        self.assertNotIn("elsewhere", note)
        self.assertNotIn("fromServer", note)

    def test_ignore_ambiguous_or_unparsed_declarations(self):
        for prefix in (
            "let a = false;",
            "const a = condition();",
            "// const a = true;",
            "const a = true; function f(a) {}",
            "const a = true; function f({a}) {}",
            "const a = true; const fn = a => a;",
            'const a = true; eval("a");',
            "const a = true;\u2028",
            "const a = true; const broken = ;",
            "const a = false; function f() {const a = true;}",
            'const text = "const a = true;";',
        ):
            self.assertEqual(
                flags.render("src.js", prefix + "\nif (a) show();", 2, 2), "", prefix
            )
        names = ["isVeryLongPreference" + str(i) for i in range(50)]
        source = (
            "".join("const " + name + " = true;\n" for name in names)
            + "use("
            + ",".join(names)
            + ");"
        )
        self.assertLessEqual(
            len(flags.render("src.js", source, 51, 51)), flags.MAX_EXTRA
        )


class BooleanReceiptTests(unittest.TestCase):
    def test_generated_pairs_and_historical_votes(self):
        import csv
        from pathlib import Path

        from scripts.boolean_study import CASES

        with (
            Path(__file__).resolve().parents[1] / "results/boolean-context/trials.csv"
        ).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 36)
        keys = {(case[0], v) for case in CASES for v in ("true", "false")}
        truth = {}
        for variant, hits, cleared, errors, tokens, cost in (
            ("baseline", 0, 0, 0, 11675, 1984700),
            ("hint", 0, 2, 1, 12834, 2427400),
            ("scope", 4, 6, 0, 13258, 2509800),
        ):
            group = [r for r in rows if r["variant"] == variant]
            self.assertEqual({(r["flag"], r["value"]) for r in group}, keys)
            for r in group:
                self.assertEqual(
                    truth.setdefault((r["flag"], r["value"]), r["truth"]), r["truth"]
                )
            results = [(r["truth"], r["vote"]) for r in group]
            self.assertEqual(results.count(("confirmed", "supported")), hits)
            self.assertEqual(results.count(("rejected", "refuted")), cleared)
            self.assertEqual(results.count(("rejected", "supported")), errors)
            self.assertEqual(sum(int(r["tokens"]) for r in group), tokens)
            self.assertEqual(sum(int(r["nanoUsd"]) for r in group), cost)
