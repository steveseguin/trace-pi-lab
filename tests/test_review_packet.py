import tempfile
import unittest
from pathlib import Path

from review_packet import JavaSnapshot


class Packets(unittest.TestCase):
    def test_spring_route_competitors_and_staleness(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            files = {
                "client/Purchase.java": """class Purchase {
  int submit(int id) {
     return post("/api/v2/invoice/{id}",id);
  }
}""",
                "other/Unrelated.java": """class Unrelated { int buy(int id){ return post("/api/v2/rebate/{id}",id); } }""",
                "billing/Invoice.java": """@RequestMapping("/api/v2")
class Invoice {
    @PostMapping("/invoice/{invoiceId}")
    int bill(int id) { return Compute.apply(id); }
}""",
                "accounting/Compute.java": "class Compute { static int apply(int a){ return a*5; } }",
                "test/Hidden.java": "class Hidden { Purchase p; }",
            }
            for path, source in files.items():
                (root / path).parent.mkdir()
                (root / path).write_text(source)
            (root / "Copy.java").symlink_to(root / "test/Hidden.java")
            index = JavaSnapshot(root)
            self.assertEqual(index.partial, 0)
            self.assertEqual(len(index.digests), 4)
            buy = index.target("client/Purchase.java", 3)
            packet = index.packet(buy)
            self.assertIn("[route /api/v2/invoice/{}] billing/Invoice.java", packet)
            self.assertIn("[type Compute] accounting/Compute.java", packet)
            self.assertNotIn("Unrelated", packet)
            self.assertNotIn("Hidden", packet)
            self.assertEqual(index.sample(123), JavaSnapshot(root).sample(123))
            (root / "billing/Invoice.java").write_text("class Changed {}")
            with self.assertRaises(ValueError):
                index.packet(buy)
            with self.assertRaises(ValueError):
                index.target("../billing/Invoice.java", 3)

    def test_long_file_and_limits(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            code = (
                "class Cart {\n"
                + "// unneeded detail\n" * 300
                + "int total(){ return 5; }\n"
                + "// long\n" * 400
                + "}"
            )
            (root / "Cart.java").write_text(code)
            index = JavaSnapshot(root)
            packet = index.packet(index.target("Cart.java", 302), limit=400)
            self.assertLessEqual(len(packet), 400)
            self.assertIn("302 int total()", packet)
            self.assertIn("[excerpt]", packet)

    def test_dense_name_does_not_expand_all_neighbors(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for i in range(100):
                folder = root / str(i)
                folder.mkdir()
                (folder / "Common.java").write_text("class Common { int get(){return 0;} }")
            idx = JavaSnapshot(root)
            self.assertEqual(len(list(idx.links("0/Common.java"))), 0)
