import unittest

from lab.enterprise.assertions import extract


def cases(statement, imports="", members="", annotation="@Test"):
    src = f"""package billing;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
{imports}
class ChargesTest {{
  {members}
  {annotation} void rounding() {{
    {statement}
  }}
}}"""
    return list(extract("billing/ChargesTest.java", src))


class AssertionTests(unittest.TestCase):
    def test_multiline_comments_constants_and_bases(self):
        actual = cases("""final int minutes=0b1_1, limit=-2_147_483_648;
        final boolean ok=true;
        // assertTrue(Invoice.extra(7));
        assertEquals(
          (07), /* note */ Invoice.round(minutes, (limit), 0xffffffff, +1),
          "assertEquals(4, Invoice.fake(1))");
        assertEquals(ok, Invoice.valid(-minutes));
        assertFalse(Invoice.valid(0));
        assertFalse(Invoice.valid(0));""")
        self.assertEqual(
            actual[0],
            {
                "framework": "JUnit 5",
                "target": "billing.Invoice",
                "method": "round",
                "expected": 7,
                "input": [3, -2147483648, -1, 1],
                "line": 11,
            },
        )
        self.assertEqual([a["expected"] for a in actual], [7, True, False, False])
        self.assertIs(actual[1]["expected"], True)
        self.assertEqual(actual[1]["input"], [-3])

    def test_junit4_qualified_and_static_target(self):
        source = """import org.junit.Assert;
import org.junit.Test;
import static org.junit.Assert.assertTrue;
import static billing.Invoice.valid;
public class Check {
    @Test() public void cents() throws Exception {
      Assert.assertEquals("label", -1, billing.Invoice.convert(1));
      assertTrue("label", valid(0xf));
    }
}"""
        actual = list(extract("Check.java", source))
        self.assertEqual([a["target"] for a in actual], ["billing.Invoice"] * 2)
        self.assertEqual([a["framework"] for a in actual], ["JUnit 4"] * 2)
        self.assertEqual(actual[1]["input"], [15])
        self.assertFalse(list(extract("Check.kt", source)))
        self.assertFalse(
            list(
                extract(
                    "Check.java",
                    source.replace("@Test()", "@Test(expected = Error.class)"),
                )
            )
        )

    def test_qualified_wildcard_and_explicit_imports(self):
        src = """package client;
import org.junit.jupiter.api.*;
import billing.Invoice;
class Example {
    @Test void calc() { Assertions.assertEquals(42, Invoice.sum(4, 38)); }
    @org.junit.jupiter.api.Test void check() {
      org.junit.jupiter.api.Assertions.assertTrue(billing.Invoice.paid(1));
    }
}"""
        actual = list(extract("Example.java", src))
        self.assertEqual([a["target"] for a in actual], ["billing.Invoice"] * 2)

    def test_shadowing(self):
        line = "assertTrue(Invoice.valid(1));"
        for members in (
            "int Invoice;",
            "class Invoice {}",
            "void assertTrue(boolean x) {}",
        ):
            with self.subTest(members=members):
                self.assertFalse(cases(line, members=members))
        self.assertFalse(cases("Object Invoice = lookup(); " + line))
        self.assertFalse(cases("int billing=0; assertTrue(billing.Invoice.valid(1));"))
        for imports in (
            "import other.Test;",
            "import static other.Assert.*;",
            "import other.Invoice; import model.Invoice;",
            "import static other.Check.assertTrue;",
        ):
            with self.subTest(imports=imports):
                self.assertFalse(cases(line, imports=imports))

    def test_control_flow_non_tests_and_invalid_source(self):
        line = "assertTrue(Invoice.valid(1));"
        for annotation in (
            "",
            "@Other",
            "@Disabled @Test",
            "@Test @Ignore",
            "@Test private",
            "@Test static",
        ):
            self.assertFalse(cases(line, annotation=annotation))
        for prefix in ("if (false) ", "return; ", "Runnable ignored=()->", "/*"):
            self.assertFalse(cases(prefix + line))
        for cls in ("@Disabled class T", "abstract class T", "class T extends Base"):
            src = f"{cls} {{ @org.junit.jupiter.api.Test void x() {{ org.junit.jupiter.api.Assertions.{line} }} }}"
            self.assertFalse(list(extract("T.java", src)))

    def test_reject_unresolved_values_and_alternate_overloads(self):
        for expr in (
            "1L",
            "1.0",
            "true",
            "(byte) 1",
            "2147483648",
            "0x100000000",
            "2*3",
            "x",
            "get()",
        ):
            with self.subTest(expr=expr):
                self.assertFalse(cases(f"int x=1; assertTrue(Invoice.valid({expr}));"))
        for line in (
            "assertEquals(1, Invoice.sum(2), 0);",
            "assertTrue(() -> Invoice.valid(2));",
            "assertTrue(valid(1));",
            "assertTrue(new Invoice().valid(1));",
            "assertEquals(Invoice.sum(1),2);",
            "assertTrue(Invoice.<Integer>valid(1));",
        ):
            with self.subTest(line=line):
                self.assertFalse(cases(line))

    def test_parent_requires_explicit_unique_source(self):
        source = """package billing;
        import org.junit.jupiter.api.Test;
        import static org.junit.jupiter.api.Assertions.assertTrue;
        import helpers.Support;
        class Checks extends Support {
            @Test void counts(){ assertTrue(Invoice.valid(1)); }
        }"""
        self.assertFalse(list(extract("Checks.java", source)))

        def run(parent):
            def lookup(name):
                self.assertEqual(name, "helpers.Support")
                return parent

            return list(extract("Checks.java", source, parent_lookup=lookup))

        rows = run(
            "package helpers; public abstract class Support { @AfterEach public void after() {} }"
        )
        self.assertEqual(rows[0]["target"], "billing.Invoice")
        for parent in (
            None,
            "package helpers; public class Support {",
            "package different; public class Support {}",
            "package helpers; @Disabled public class Support {}",
            "package helpers; public class Support extends Base {}",
            "package helpers; public class Support implements Methods {}",
            "package helpers; public class Support { boolean Invoice; }",
            "package helpers; public class Support { void assertTrue(boolean x){} }",
            "package helpers; class Support {}",
        ):
            with self.subTest(parent=parent):
                self.assertFalse(run(parent))

    def test_parent_can_shadow_static_target(self):
        source = """package billing;
        import org.junit.jupiter.api.Test;
        import static billing.Invoice.valid;
        import static org.junit.jupiter.api.Assertions.assertTrue;
        class Checks extends Base { @Test void counts(){ assertTrue(valid(1)); } }"""
        parent = {
            "billing.Base": "package billing; class Base { boolean valid(int x){ return false; } }"
        }
        self.assertFalse(list(extract("Checks.java", source, parent_lookup=parent.get)))
        parent["billing.Base"] = "package billing; class Base {}"
        self.assertEqual(
            len(list(extract("Checks.java", source, parent_lookup=parent.get))), 1
        )

    def test_junit3_only_direct_public_testcase_methods(self):
        src = """package billing;
        import junit.framework.TestCase;
        public class Checks extends TestCase {
            public void testCents() { assertEquals("units", 10, Invoice.cents(1)); }
            public void helper() { assertTrue(Invoice.valid(1)); }
            private void testValid() { assertTrue(Invoice.valid(1)); }
        }"""
        (row,) = list(extract("Checks.java", src))
        self.assertEqual(
            (row["framework"], row["method"], row["expected"]), ("JUnit 3", "cents", 10)
        )
        for changed in (
            src.replace("junit.framework.", "custom."),
            src.replace("public class", "class"),
            src.replace("TestCase;", "TestCase; import static other.A.assertEquals;"),
            src.replace(
                "public void testCents", "void assertEquals(){} public void testCents"
            ),
            src.replace("Invoice.cents", "this.Invoice.cents"),
        ):
            with self.subTest(changed=changed):
                self.assertFalse(list(extract("Checks.java", changed)))
