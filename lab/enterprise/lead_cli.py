"""Import external functional findings, compare reviewers and grade evidence."""

import json
from pathlib import Path

from lab.v2.index import require

from . import lead_report, leads, replay, sweep


def configure(sub):
    actions = sub.add_parser("leads", help=__doc__).add_subparsers(
        dest="action", required=True
    )
    add = actions.add_parser("import", help="map a report against the indexed snapshot")
    add.add_argument("path", type=Path)
    commit = add.add_mutually_exclusive_group()
    commit.add_argument("--preview", action="store_true")
    commit.add_argument(
        "--expect-batch",
        dest="expected",
        metavar="ID",
        help="save only if the mapped report matches the batch ID from --preview",
    )
    run = actions.add_parser(
        "run",
        help="preview queued work, reuse existing answers or start a bounded review",
    )
    sweep.guard_options(run)
    run.add_argument("--mode", choices=leads.MODES, default="blind")
    run.add_argument(
        "--direct",
        action="store_true",
        dest="direct_worker",
        help="use direct local, OpenAI or NVIDIA requests for all selected profiles",
    )
    run.add_argument(
        "--config",
        dest="configs",
        action="append",
        type=Path,
        help="repeat for A/B on the same inventory",
    )
    run.add_argument("--live", action="store_true")
    run.add_argument("--allow-hosted", dest="hosted", action="store_true")
    run.add_argument(
        "--reuse-only",
        action="store_true",
        help="match existing blind behavioral answers offline",
    )
    run.add_argument(
        "--retry",
        action="store_true",
        help="also retry previously interrupted or incomplete work",
    )
    run.add_argument(
        "--disputed",
        action="store_true",
        help="challenge only conflicting or uncertain verification replies",
    )
    for k, n in (
        ("count", 1),
        ("tokens", 64000),
        ("seconds", 180),
        ("workers", 1),
        ("output-tokens", 1600),
    ):
        run.add_argument("--" + k, type=int, default=n)
    status = actions.add_parser(
        "status", help="review outcomes, costs and matched comparisons"
    )
    status.add_argument("--offset", type=int, default=0)
    status.add_argument(
        "--export", type=Path, help="write the full private case matrix as JSON"
    )
    show = actions.add_parser(
        "show", help="inspect original reports, pinned source, answers and evidence"
    )
    show.add_argument("issue")
    for p in (run, status, show):
        p.add_argument(
            "--batch", help="report ID, defaults to latest for current snapshot"
        )
    for p in (run, status):
        p.add_argument(
            "--sample",
            type=int,
            default=0,
            help="stable sample of mapped unique cases, 0 for all",
        )
        p.add_argument("--seed", default="pilot")
        p.add_argument(
            "--legacy-sample",
            action="store_true",
            help="reproduce a v1 sample from before context-independent sampling",
        )


def apply(db, action, **kwargs):
    if action == "import":
        path = kwargs.pop("path")
        require(
            path.is_file() and path.stat().st_size <= leads.LIMIT,
            "Use a report up to 24 MB.",
        )
        return leads.ingest(
            db, name=path.name, text=path.read_text(encoding="utf-8-sig"), **kwargs
        )
    if action == "run":
        paths = kwargs.pop("configs") or []
        return replay.run(
            db, configs=[json.loads(p.read_text()) for p in paths], **kwargs
        )
    if action == "show":
        return lead_report.detail(db, **kwargs)
    destination = kwargs.pop("export")
    data = lead_report.report(db, full=bool(destination), **kwargs)
    if destination:
        with destination.open("x", encoding="utf-8") as out:
            json.dump(data, out, indent=2)
        return {"file": str(destination), "cases": data["total"]}
    return data
