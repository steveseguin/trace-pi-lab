"""A small multi-service fixture for the actual indexer, queue and Pi CLI."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from dashboard.indexer import Index


class SyntheticProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        work = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        repo = work / "sample"
        agent = work / "pi"
        agent.mkdir()
        provider = {
            "baseUrl": pi.API,
            "apiKey": "${NVIDIA_API_KEY}",
            "models": [{"id": pi.DEFAULT, "compat": {"maxTokensField": "max_tokens"}}],
        }
        (agent / "models.json").write_text(json.dumps({"providers": {"nvidia": provider}}))
        cls.enterClassContext(patch.object(pi, "AGENT", agent))
        cls.enterClassContext(patch.object(pi, "REPO", repo))
        cls.enterClassContext(patch.object(pi, "SECRET", work / "absent.env"))
        for folder in (
            ".git",
            "ts-ui-dashboard/static",
            "ts-ticket-office-service/bin",
            "ts-order-service/src/main",
            "ts-order-service/src/test",
            "ts-rebook-service/src/main",
            "ts-voucher-service",
        ):
            (repo / folder).mkdir(parents=True, exist_ok=True)
        for path in (
            "pom.xml",
            "docker-compose.yml",
            "ts-ui-dashboard/nginx.conf",
            "ts-ticket-office-service/app.js",
            "ts-ticket-office-service/package.json",
            "ts-voucher-service/server.py",
            "ts-voucher-service/db.sql",
            "ts-voucher-service/requirements.txt",
        ):
            (repo / path).touch()
        (repo / "ts-ticket-office-service/app.js").write_text("function ticket() { return 42; }\n")
        (repo / "ts-voucher-service/server.py").write_text("def offer():\n    return 42\n")
        (repo / "ts-order-service/src/main/Orders.java").write_text(
            '@RequestMapping("/api/v1/orders") class Orders {\n'
            '    @DeleteMapping("/cancel") int cancel() { return 1; }\n'
            "    int deleteOrder() { return 3; }\n"
            + "".join(f"    int entry{i}() {{ return {i}; }}\n" for i in range(28))
            + "}\n"
        )
        (repo / "ts-rebook-service/src/main/Booking.java").write_text(
            "class Booking {\n"
            "    int change() { return deleteOrder(); }\n"
            "    int deleteOrder() {\n"
            '        int result = send("/api/v1/orders/cancel");\n'
            "        return result;\n"
            "    }\n"
            "}\n"
        )
        cls.index = Index(repo)
        cls.f = next(
            f
            for f in cls.index.functions
            if f["name"] == "deleteOrder" and f["cluster"] == "ts-rebook-service"
        )
