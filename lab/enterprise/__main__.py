"""Trace CLI for indexing code, reviewing projects and auditing coverage."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pi_harness as pi
from lab.v2.index import require

from . import onsite
from .catalog import connect, coverage, refresh, rollback, validate
from .runner import execute, report, status, verify
from .runtime import inspect_runtime
from .search import packet


def load(path):
    return json.loads(Path(path).read_text())


def doctor(config):
    validate(config)
    pi_runtime = inspect_runtime()
    return {
        "workers": {
            "direct": {"dependenciesAvailable": True, "missing": []},
            "pi": {
                "dependenciesAvailable": pi_runtime["available"],
                "missing": pi_runtime["missing"],
            },
        },
        "endpointChecked": False,
        "modelConfigured": bool(config.get("profile", {}).get("model")),
        "operatorFacts": len(config.get("facts", [])),
        "activeFileFacts": sum(
            config["repos"][fact["path"].partition("/")[0]].get("active") is True
            for fact in config.get("facts", [])
        ),
        "factEvidence": bool(config.get("factEvidence")),
        # Preserve the original Pi-only fields for existing clients.
        **pi_runtime,
        "approvedFiles": sum(len(m["paths"]) for m in config["repos"].values()),
        "repositories": len(config["repos"]),
        "setupTokens": 0,
        "model": config.get("profile", {}).get("model", ""),
        "provider": config.get("profile", {}).get("provider", "local"),
        "python": sys.version.split()[0],
    }


def apply(conn, op, config=None, **values):
    if op == "docs":
        from . import guide

        return guide.apply(conn, **values)
    if op == "outline":
        from . import outline

        return outline.write(conn, **values)
    if op == "leads":
        from . import lead_cli

        return lead_cli.apply(conn, **values)
    if op == "contracts":
        from . import contracts

        return contracts.apply(conn, **values)
    if op == "triage":
        from . import triage

        return triage.apply(conn, **values)
    if op == "spot-check":
        from . import spot

        return spot.apply(conn, **values)
    if op == "campaign":
        from . import campaign

        return campaign.apply(conn, **values)
    if op == "sweep":
        from . import sweep

        return sweep.apply(conn, **values)
    if op == "probe":
        from .probes import inspect

        return inspect(conn, **values)
    if op == "notes":
        from .shared import notebook

        return notebook(conn, **values)
    if op == "map":
        from .shared import overview

        return overview(conn, **values)
    if op == "onsite":
        return onsite.preview(conn, config, **values)
    if op == "batch":
        return onsite.review_batch(conn, **values)
    if op in ("init", "refresh", "doctor"):
        data = load(config)
        if op == "doctor":
            return doctor(data)
        return refresh(conn, Path(config).resolve().parent / data["root"], data)
    if op == "knowledge":
        from .registry import registry

        return registry(conn, **values)
    if op == "coverage":
        return {
            **coverage(conn),
            "runs": [
                dict(x)
                for x in conn.execute(
                    "select run,gen,paused from runs order by started desc"
                )
            ],
        }
    if op == "rollback":
        rollback(conn, values["generation"])
        return coverage(conn)
    if op == "query":
        return packet(conn, values["path"], int(values["line"]), directional=True)
    if op in ("explore", "review"):
        require(
            (op == "review") == ("change" in values),
            "autonomous starts cannot include a change",
        )
        return execute(conn, **values)
    if op == "verify":
        return verify(conn, values["bundle"])
    if op == "status":
        return status(conn, values["run"])
    if op == "report":
        return report(conn, values["run"])
    if op in ("pause", "resume"):
        run = values["run"]
        with conn:
            require(
                conn.execute(
                    "update runs set paused=? where run=?", (op == "pause", run)
                ).rowcount,
                "unknown run",
            )
        return report(conn, run)
    raise ValueError("unknown operation")


def main():
    from . import backlog

    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, default=Path("private/enterprise/trace.sqlite")
    )
    sub = parser.add_subparsers(dest="op", required=True)
    demo = sub.add_parser(
        "demo", help="start an isolated two-repository example without inference"
    )
    demo.add_argument("--port", type=int, default=8732)
    onsite.configure(sub)
    from . import (
        campaign,
        contracts,
        guide,
        lead_cli,
        local_screen,
        spot,
        sweep,
        triage,
    )

    lead_cli.configure(sub)
    guide.configure(sub)
    outline = sub.add_parser("outline", help="export a private source-linked Markdown outline")
    outline.add_argument("--output", type=Path, required=True)
    outline.add_argument("--repo", help="limit to one repository")
    contracts.configure(sub)
    triage.configure(sub)
    campaign.configure(sub)
    spot.configure(sub)
    local_screen.configure(sub)
    sub.add_parser("nvidia-models", help="list the public NVIDIA catalog without inference")
    sweep.configure(sub)
    backlog.configure(sub.add_parser("backlog", help=backlog.__doc__))
    for op in ("init", "refresh", "doctor", "serve"):
        p = sub.add_parser(
            op,
            description=(
                "Validate inventory settings and check worker dependencies offline. "
                "Read workers.direct and workers.pi separately. The legacy available "
                "and missing fields describe Pi. No model or source files are checked."
                if op == "doctor"
                else None
            ),
        )
        p.add_argument(
            "--config",
            default="private/site.json",
            help="approved inventory (default private/site.json)",
        )
        if op == "serve":
            p.add_argument("--port", type=int, default=8732)
            p.add_argument(
                "--direct", action="store_true",
                help="open with the direct local worker selected, without starting inference",
            )
    from .probes import RULES

    p = sub.add_parser(
        "probe", help="sample documented Java behavior without model calls"
    )
    p.add_argument("path", nargs="?")
    p.add_argument("line", type=int, nargs="?")
    p.add_argument("--limit", type=int, default=100)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--rule", choices=sorted(RULES))
    mode.add_argument("--cases", dest="examples", type=load)
    sub.add_parser("coverage")
    p = sub.add_parser(
        "scores", help="show or share cumulative model scores without starting work"
    )
    action = p.add_mutually_exclusive_group()
    action.add_argument(
        "--all",
        dest="all_sources",
        action="store_true",
        help="include imported and checkout scores",
    )
    action.add_argument(
        "--export",
        type=Path,
        dest="export_file",
        metavar="FILE",
        help="write a local-only aggregate snapshot",
    )
    action.add_argument(
        "--import",
        type=Path,
        dest="import_file",
        metavar="FILE",
        help="load or update a peer snapshot",
    )
    action.add_argument(
        "--forget", metavar="SOURCE", help="remove a manually imported snapshot"
    )
    action.add_argument(
        "--publish",
        action="store_true",
        help="save local aggregates under results/scorecards without committing",
    )
    action.add_argument(
        "--check", action="store_true", help="validate all checkout score files"
    )
    p = sub.add_parser(
        "notes", help="inspect or retire unverified reviewer observations"
    )
    p.add_argument("--retire", type=int)
    p.add_argument("--reason")
    p.add_argument("--limit", type=int, default=30)
    p = sub.add_parser("map", help="build and inspect the static operation graph")
    for flag in ("repo", "package", "path"):
        p.add_argument("--" + flag)
    p.add_argument("--line", type=int)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--hops", type=int, default=3)
    p = sub.add_parser("knowledge")
    p.add_argument("--term", default="")
    p.add_argument("--limit", type=int, default=50)
    p = sub.add_parser("query")
    p.add_argument("path")
    p.add_argument("line", type=int)
    for op in ("explore", "review"):
        p = sub.add_parser(op)
        if op == "review":
            p.add_argument("--change", required=True, type=load)
            p.add_argument("--mapped", action="store_true")
        else:
            p.add_argument("--seed", type=int, default=40721)
            p.add_argument("--count", type=int, default=1)
            p.add_argument("--workers", type=int, default=1)
            p.add_argument("--starts-per-minute", type=int, default=0)
            p.add_argument("--pool-mib", type=int, default=2048)
            p.add_argument(
                "--policy",
                choices=("targeted", "uniform", "imports", "linked", "mapped"),
                default="targeted",
            )
        p.add_argument("--live", action="store_true")
        p.add_argument(
            "--focused",
            action="store_true",
            help="limit evidence to the selected operation and structural links",
        )
        p.add_argument(
            "--compact", action="store_true", help="use the shorter review prompt"
        )
        p.add_argument(
            "--challenge",
            action="store_true",
            help="allow a second packet check of disputed P1/P2 alerts",
        )
        p.add_argument(
            "--memory",
            action="store_true",
            help="reuse exact reviewed inputs in this operator database",
        )
        p.add_argument("--allow-hosted", dest="hosted", action="store_true")
        p.add_argument("--seconds", type=int, default=180)
        p.add_argument("--tokens", type=int, default=64000)
    for op in ("pause", "resume", "report", "status"):
        sub.add_parser(op).add_argument("run")
    sub.add_parser("rollback").add_argument("generation")
    sub.add_parser("verify").add_argument("--bundle", type=load, required=True)
    args = vars(parser.parse_args())
    db = args.pop("db")
    if args["op"] == "local-screen":
        args.pop("op")
        print(json.dumps(local_screen.screen(**args), indent=2))
        return
    if args["op"] == "nvidia-models":
        from . import nvidia

        print(json.dumps(nvidia.models(), indent=2))
        return
    if args["op"] == "scores":
        from . import score_exchange

        args.pop("op")
        print(json.dumps(score_exchange.command(db, **args), indent=2))
        return
    if args["op"] == "demo":
        from .web import serve

        # Always use a dedicated demo root. It must never reuse the main inventory.
        folder = Path("private/trace-demo")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        demo_config = folder / "inventory.json"
        if not demo_config.exists():
            demo_data = load(pi.ROOT / "examples/enterprise/inventory.json")
            demo_data.update(
                root=str((pi.ROOT / "examples/enterprise").resolve()),
                environment="Trace demo",
                profile={"provider": "local", "port": 8000},
            )
            onsite.write(demo_config, demo_data)
        demo_db = folder / "example.sqlite"
        conn = connect(demo_db)
        try:
            apply(conn, "init", config=demo_config)
            result = campaign.apply(conn)
        finally:
            conn.close()
        print(
            f"Trace demo · two repositories · {result['assignments']} assignments · no model requests. Your workspace is separate.",
            flush=True,
        )
        return serve(demo_db, demo_config, args["port"])
    if args["op"] in {"serve", "init", "refresh", "onsite", "doctor"}:
        config = Path(args["config"])
        if not config.is_file():
            raise ValueError(
                f"No inventory at {config}. Run ./setup.sh --manual /path/to/your-repository or pass --config with an existing file."
            )
        try:
            data = load(config)
            validate(data)
            require(
                isinstance(data.get("root"), str) and data["root"],
                "missing root directory",
            )
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ValueError(f"Check {config} before continuing. {error}") from error
        if args["op"] == "doctor":
            print(json.dumps(doctor(data), indent=2))
            return
    if args["op"] == "prepare":
        args.pop("op")
        print(json.dumps(onsite.prepare(**args), indent=2))
        return
    if args["op"] == "backlog":
        args.pop("op")
        return backlog.run(**args)
    db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args["op"] == "serve":
        from .web import serve

        return serve(db, args["config"], args["port"], direct=args["direct"])
    conn = connect(db)
    try:
        print(json.dumps(apply(conn, **args), indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        message = str(error)
        if message == "no published index":
            message = "No index yet. Open ./trace serve and choose Setup & Pi → Build index & queues, or run ./trace init."
        if isinstance(error, FileExistsError):
            message = (
                f"{error.filename} exists. Use a new output path to preserve your work."
            )
        sys.exit(f"Trace could not continue. {message}")
