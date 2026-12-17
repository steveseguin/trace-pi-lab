import unittest

from lab import engine, skill, variants


class TestVariants(unittest.TestCase):
    def test_quote_resolver_single_file_unique_line(self):
        a = {"verdict": "bug", "where": "A.java:9", "quote": "return 0;"}
        src = {"test/A.java": "class A {\n   return 0;\n}"}
        self.assertEqual(variants.quoted_line(a, src), "A.java:2")
        self.assertEqual(a["where"], "A.java:9")
        self.assertIsNone(variants.quoted_line(a, src | {"other/A.java": "return 1;"}))
        self.assertIsNone(variants.quoted_line(a, {"A.java": "return 0;\nreturn 0;"}))
        for invalid in (None, "return  0;", "", "return 0;\n}", "}", "return 1;", "return"):
            self.assertIsNone(variants.quoted_line(a | {"quote": invalid}, src))
        self.assertIsNone(variants.quoted_line(a | {"where": "B.java:2"}, src))
        self.assertIsNone(variants.quoted_line(a | {"verdict": "clean"}, src))

    def test_preserve_shared_prompt_and_schema(self):
        for a in ("vanilla", "map"):
            self.assertEqual(
                variants.prompt("work", a, "PACKET"), engine.instruction("work", a, "PACKET")
            )
        for a in variants.SKILLS:
            prompt = variants.prompt("work", a, "PACKET")
            self.assertIn("PACKET", prompt)
            self.assertIn(engine.FORMAT, prompt)
            self.assertEqual(a == "inline", skill.body() in prompt)
            self.assertEqual(a == "quote", '"quote"' in prompt)
            self.assertEqual(a == "skill", "use the service-contracts skill" in prompt)
        with self.assertRaises(ValueError):
            variants.prompt("work", "observations", "PACKET", [])
        obs = variants.prompt("work", "observations", "PACKET", [42] * len(variants.PROBES))
        self.assertEqual(obs.count("-> 42"), len(variants.PROBES))
