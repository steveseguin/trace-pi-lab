"""Only compile fixed test fixtures. The probe interpreter never runs project code."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from lab.enterprise.java_values import MAX, MIN, Machine, Unsupported
from tests.test_probes import sample


def linked(expr="Scale.twice(a)", owner="Scale", name="twice", binding=None):
    entry = sample("return " + expr + ";")
    child = {
        **sample("return a*2;", params="int a"),
        "id": "E2",
        "name": name,
        "path": f"unit/{owner}.java",
        "details": {"implements": [f"{owner}.{name}/1"]},
    }
    child["text"] = child["text"].replace("apply(", name + "(")
    link = {
        "from": "E1",
        "to": "E2",
        "via": "call",
        "line": 7,
        "binding": binding or f"unit.{owner}.{name}/1",
    }
    return [entry, child], [link]


class JavaSemantics(unittest.TestCase):
    def test_target_resolution(self):
        for expr in ("Scale.twice(a)", "unit.Scale.twice(a)"):
            vm = Machine(*linked(expr))
            self.assertEqual(vm.run([5, 7])[:2], (10, [["E2", 7, 10], ["E1", 7, 10]]))
        self.assertEqual(Machine(*linked("twice(a)", "Price")).run([2, 3])[0], 4)
        self.assertEqual(
            Machine(*linked("Math.abs(a)", "Math", "abs")).run([-3, 4])[0], -6
        )
        sources, edges = linked()
        sources[1]["path"] = "unit/Other.java"  # non-public class
        self.assertEqual(Machine(sources, edges).run([6, 0])[0], 12)

    def test_reject_unreliable_bindings(self):
        sources, edges = linked()
        for files, links in [
            linked("wrong.Scale.twice(a)"),
            linked("Scale.twice(a)", "Scale", "other", "unit.Scale.twice/1"),
            linked("Scale.twice(a)", "Other", "twice", "unit.Scale.twice/1"),
            linked("twice(a)"),
            (sources, edges * 2),
            (sources + sources[1:], edges),
            (sources, [dict(edges[0], line=2)]),
            (sources, [dict(edges[0], to="E9")]),
            (sources, [dict(edges[0], binding="unit.Scale.twice/2")]),
            (sources[:1] + [dict(sources[1], active=None)], edges),
            (
                sources[:1]
                + [
                    dict(
                        sources[1],
                        details={"implements": ["Other.twice/1", "Scale.twice/1"]},
                    )
                ],
                edges,
            ),
        ]:
            with self.subTest(files=files, links=links), self.assertRaises(Unsupported):
                Machine(files, links).run([1, 2])

    def test_unsupported(self):
        for expr in [
            "Math.addExact(a, 1)",
            "Math.incrementExact(a)",
            "Math.subtractExact(b,1)",
            "Math.absExact(b)",
            "Math.negateExact(b)",
            "Math.multiplyExact(a,2)",
            "Math.floorDiv(a,0)",
            "Math.floorMod(a,0)",
            "Integer.divideUnsigned(a,0)",
            "Integer.remainderUnsigned(a,0)",
            "Math.sum(a,b)",
            "Integer.abs(a)",
            "Math.round(a)",
            "0x1ffff_ffff",
            "0xffffL",
            "2147483648",
            "(a == null) ? 1 : 2",
            "Math.abs(a) + unbound(a)",
        ]:
            with self.subTest(expr=expr), self.assertRaises(Unsupported):
                Machine([sample("return " + expr + ";")], []).run([MAX, MIN])
        for body in [
            r"// \u000a return 9;" + "\nreturn 1;",
            "int java = 1; return java.lang.Math.min(a,b);",
        ]:
            with self.assertRaises(Unsupported):
                Machine([sample(body)], []).run([0, 1])

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "requires JDK")
    def test_java_oracle(self):
        # All expressions and inputs are fixed here, independent of inspected files.
        exprs = [
            "a + b",
            "a - b",
            "a * b",
            "a / b",
            "a % b",
            "a >>> b",
            "a << b",
            "a >> b",
            "Math.floorDiv(a,b)",
            "Math.floorMod(a,b)",
            "Math.abs(a)",
            "StrictMath.max(a,b)",
            "Integer.sum(a,b)",
            "Integer.compare(a,b)",
            "Integer.compareUnsigned(a,b)",
            "Integer.divideUnsigned(a,b)",
            "Integer.remainderUnsigned(a,b)",
            "Integer.rotateLeft(a,b)",
            "Integer.rotateRight(a,b)",
            "Integer.bitCount(a)",
            "Integer.numberOfLeadingZeros(a)",
            "Integer.numberOfTrailingZeros(a)",
            "Integer.highestOneBit(a)",
            "Integer.lowestOneBit(a)",
            "Integer.signum(a)",
            "(a > 0 ^ b < 0) ? 0x8000_0000 : 0b11 | 011",
            "0xffff_ffff ^ a",
            "Math.addExact(a >> 2, b >> 2)",
            "Math.subtractExact(a >> 2, b >> 2)",
            "Math.multiplyExact(a & 7, b & 7)",
            "Math.incrementExact(a >> 1)",
            "Math.decrementExact(b >> 1)",
            "Math.negateExact(a >> 1)",
            "java.lang.Integer.MIN_VALUE + Integer.SIZE + Integer.BYTES",
        ]
        rows = [
            (MIN, -1),
            (-1, MIN),
            (MAX, MAX),
            (-23, 7),
            (23, -7),
            (0, -8),
            (-7, -33),
            (1, 32),
            (42, 1),
        ]
        fixture = (
            "final class Oracle { static void check(int a,int b) {"
            + "".join("System.out.println(" + expr + ");" for expr in exprs)
            + "} public static void main(String[] args) {"
            + "".join(f"check({a},{b});" for a, b in rows)
            + "}}"
        )
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "Oracle.java").write_text(fixture)
            subprocess.run(
                ["javac", "-proc:none", "Oracle.java"],
                cwd=folder,
                check=True,
                timeout=20,
            )
            output = subprocess.run(
                ["java", "-cp", ".", "Oracle"],
                cwd=folder,
                check=True,
                timeout=20,
                capture_output=True,
                text=True,
            )
        answers = output.stdout.splitlines()
        self.assertEqual(len(answers), len(rows) * len(exprs))
        for j, expr in enumerate(exprs):
            vm = Machine([sample("return " + expr + ";")], [])
            for i, args in enumerate(rows):
                with self.subTest(expr=expr, args=args):
                    self.assertEqual(vm.run(args)[0], int(answers[i * len(exprs) + j]))
