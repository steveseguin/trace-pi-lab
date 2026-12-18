import unittest

from lab.enterprise.csv_assertions import extract

SOURCE = """package billing;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import static org.junit.jupiter.api.Assertions.*;
import prices.Rate;

class RatesTest {
    @ParameterizedTest
    @CsvSource({"-2147483648, 2147483647", /*a*/ "+1, 30", "1, 30",})
    void charge(final int value, int expected) {
        assertEquals(expected, Rate.charge(value));
    }
}"""


def read(source):
    return list(extract("billing/RatesTest.java", source))


class CsvAssertions(unittest.TestCase):
    def test_limited_rows_duplicates_and_locations(self):
        rows = read(SOURCE)
        self.assertEqual(
            rows[0],
            {
                "framework": "JUnit 5",
                "target": "prices.Rate",
                "method": "charge",
                "line": 11,
                "row": 1,
                "input": [-2147483648],
                "expected": 2147483647,
            },
        )
        self.assertEqual(
            [(r["row"], r["input"], r["expected"]) for r in rows[1:]],
            [(2, [1], 30), (3, [1], 30)],
        )
        self.assertEqual(
            read(SOURCE.replace("@CsvSource(", "@CsvSource(value = ")), rows
        )
        self.assertEqual(list(extract("rates.kt", SOURCE)), [])

    def test_boolean_expectations_and_static_imports(self):
        source = """import static fees.Scale.allowed;
        import static org.junit.jupiter.api.Assertions.assertEquals;
        class Check {
           @org.junit.jupiter.params.ParameterizedTest()
           @org.junit.jupiter.params.provider.CsvSource({"0, false","1,TRUE"})
           public void valid(int x, boolean ok) {
               assertEquals(ok, allowed(x), "literal");
           }
        }"""
        rows = read(source)
        self.assertEqual([r["target"] for r in rows], ["fees.Scale"] * 2)
        self.assertIs(rows[0]["expected"], False)
        self.assertIs(rows[1]["expected"], True)
        self.assertEqual(read(source.replace("1,TRUE", "1,yes")), rows[:1])

    def test_single_rows_qualified_names(self):
        for assertion, expected in [("assertTrue", True), ("assertFalse", False)]:
            source = f"""package billing;
            import org.junit.jupiter.params.ParameterizedTest;
            import org.junit.jupiter.params.provider.CsvSource;
            import org.junit.jupiter.api.Assertions;
            class ChargeTest {{
              @CsvSource("2") @ParameterizedTest
              void check(int x) {{ Assertions.{assertion}(Rate.ok(-x, 2)); }}
            }}"""
            rows = read(source)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["input"], [-2, 2])
            self.assertEqual(rows[0]["target"], "billing.Rate")
            self.assertIs(rows[0]["expected"], expected)

    def test_exclude_ambiguous_and_disabled(self):
        for old, new in [
            ("@ParameterizedTest", "@Disabled @ParameterizedTest"),
            ("class RatesTest", "@Disabled class RatesTest"),
            ("class RatesTest", "class RatesTest extends Base"),
            ("class RatesTest", "abstract class RatesTest"),
            ("@ParameterizedTest", "@Test"),
            ("@ParameterizedTest", '@ParameterizedTest(name="label")'),
            ("@CsvSource(", "@CsvSource(delimiter='|', value="),
            ("@CsvSource(", "@CsvSource(textBlock="),
            ("final int value", "@ConvertWith(Custom.class) int value"),
            ("final int value", "Integer value"),
            ("int expected", "int[] expected"),
            ("void charge", "static void charge"),
            ("void charge", "private void charge"),
            ("@CsvSource", "@other.CsvSource"),
            ("org.junit.jupiter.params.provider.CsvSource", "other.CsvSource"),
            ("org.junit.jupiter.api.Assertions", "org.junit.Assert"),
            ("import prices.Rate;", "import prices.Rate; import other.Rate;"),
            ("import prices.Rate;", "import prices.*; import other.*;"),
            (
                "import prices.Rate;",
                "import prices.Rate; import static other.Assert.*;",
            ),
            ("class RatesTest {", "class RatesTest { int Rate;"),
            (
                "class RatesTest {",
                "class RatesTest { void assertEquals(int a,int b) {}",
            ),
            ("Rate.charge(value)", "other(value)"),
            ("Rate.charge(value)", "Rate.charge(value + 1)"),
            ("Rate.charge(value)", "new Rate().charge(value)"),
            ("assertEquals(", "if (value > 0) assertEquals("),
            ("assertEquals(", "value++; assertEquals("),
            ("assertEquals(", "/*"),
            ("/*a*/", r"/*\u000a*/"),
        ]:
            with self.subTest(new=new):
                self.assertFalse(read(SOURCE.replace(old, new)))
        self.assertFalse(read(SOURCE.replace("value", "Rate")))

    def test_no_implicit_coercion(self):
        source = SOURCE.replace(
            '"-2147483648, 2147483647", /*a*/ "+1, 30", "1, 30",',
            '"01,2", "0xA,3", "1,,3", "2147483648,3", "-2147483649,2", "1,", "false,1", "42", "2,4"',
        )
        rows = read(source)
        self.assertEqual([(r["row"], r["input"]) for r in rows], [(9, [2])])
        self.assertFalse(read(source.replace('"2,4"', "ROW")))
