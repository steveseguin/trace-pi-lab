"""Spring routes belong to declarations, never a whole file."""

import tempfile
import unittest
from pathlib import Path

from dashboard.indexer import Index


class SpringRoutesTest(unittest.TestCase):
    def test_method_only_class_prefix_and_multiple_controllers(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            api = root / "ts-order-service/src/main/Api.java"
            caller = root / "ts-payment-service/src/main/Client.java"
            for file in (api, caller):
                file.parent.mkdir(parents=True)
            api.write_text("""
                // @RequestMapping("/ignore")
                class Cart {
                  @RequestMapping("/api/v1/cart/total") int total() { return 4; }
                  @GetMapping("/api/v1/cart/qty") int qty() { return 1; }
                }
                @RequestMapping(path="/api/v1/orders/")
                class Orders {
                  @GetMapping("/{id}") int lookup() { return 1; }
                  @RequestMapping(method=RequestMethod.POST,value="/pay") int pay() { return 2; }
                  @GetMapping int list() { return 3; }
                }
                class After {
                  @GetMapping("/api/v1/after") int after() { return 1; }
                }
            """)
            caller.write_text("""
                class Client {
                    int getTotal(){ return send("/api/v1/cart/total"); }
                    int getOrder(){ return send("/api/v1/orders/" + id, HttpMethod.GET); }
                    int payOrder(){ return send("/api/v1/orders/pay", HttpMethod.POST); }
                }
            """)
            index = Index(root)
            ids = {f["name"]: f["id"] for f in index.functions}
            for name, path in (
                ("total", "/api/v1/cart/total"),
                ("qty", "/api/v1/cart/qty"),
                ("lookup", "/api/v1/orders/{}"),
                ("pay", "/api/v1/orders/pay"),
                ("list", "/api/v1/orders"),
                ("after", "/api/v1/after"),
            ):
                self.assertEqual(index.refs[ids[name]][0], (path,))
                self.assertEqual(index.edges[ids[name]], {})
            self.assertEqual(index.refs[ids["pay"]][1], "POST")
            for op, dest in (("getTotal", "total"), ("getOrder", "lookup"), ("payOrder", "pay")):
                self.assertIn(ids[dest], index.edges[ids[op]])
                self.assertIn(ids[op], index.inbound[ids[dest]])

    def test_every_class_and_method_alias_has_a_reverse_link(self):
        with tempfile.TemporaryDirectory() as work:
            api = Path(work) / "ts-order-service/src/main/Api.java"
            caller = Path(work) / "ts-payment-service/src/main/Client.java"
            for file in (api, caller):
                file.parent.mkdir(parents=True)
            api.write_text("""
                @RequestMapping({"/api/v1/orders","/api/v2/orders"})
                class Api {
                    @GetMapping(path={"/list", "/all"}) int list() {return 1;}
                }
            """)
            urls = [f"/api/v{v}/orders/{op}" for v in (1, 2) for op in ("list", "all")]
            caller.write_text(
                "class Client {"
                + "\n".join(
                    f'int call{i}(){{return send("{url}", HttpMethod.GET);}}'
                    for i, url in enumerate(urls)
                )
                + "}"
            )
            index = Index(work)
            ids = {f["name"]: f["id"] for f in index.functions}
            dest = ids["list"]
            self.assertEqual(len(index.inbound[dest]), 4)
            for i, url in enumerate(urls):
                source = ids[f"call{i}"]
                self.assertEqual(index.edges[source][dest], "Route GET " + url)
                self.assertIn(source, index.inbound[dest])
