"""Evaluator-side checks, never imported by the reviewer."""

from collections import Counter

from .index import digest, require, snapshot
from .score import validate


def prepare(root, cases, labels, development):
    """Commit independently assigned labels before seeing model output."""
    validate(cases, labels)
    require(len({digest(c) for c in cases.values()}) == 280, "repeated assignment")
    prior = {
        (name, r["revision"])
        for c in development.values()
        for name, r in c["repos"].items()
    }
    families = {}
    for cid, l in labels.items():
        c = cases[cid]
        files = snapshot(root, c)
        require(
            not prior.intersection((n, r["revision"]) for n, r in c["repos"].items()),
            "development overlap",
        )
        repo = c["target"].split("/")[0]
        require(c["repos"][repo]["active"] is True, "inactive start")
        require(1 <= c["line"] <= len(files[c["target"]].splitlines()), "bad start")
        for e in l.get("endpoints", []):
            require(
                e["path"] in files
                and 1 <= e["line"] <= len(files[e["path"]].splitlines()),
                "bad endpoint",
            )
            require(
                c["repos"][e["path"].split("/")[0]]["active"] is True,
                "inactive endpoint",
            )
        if l["kind"] in ("event", "http"):
            require(
                l["mixed"]
                == (len({e["path"].rsplit(".", 1)[-1] for e in l["endpoints"]}) > 1),
                "mixed-language label",
            )
        families.setdefault(l["family"], Counter()).update([l["kind"]])
    return {"seal": digest(labels), "tasks": digest(cases), "families": families}


def replay(root, manifest, rows, grades, labels):
    """Resolve every citation against the exact source again. No reviewer code runs."""
    verified = []
    for r in rows:
        case = manifest["cases"][r["id"]]
        require(
            digest(case) == r["caseHash"] and r["variant"] == manifest["variant"],
            "changed task",
        )
        files = snapshot(root, case, r["arm"] == "pr")
        revisions = {
            k: v["revision"]
            for k, v in case["repos"].items()
            if k in {p.split("/")[0] for p in files}
        }
        require(revisions == r["revisions"], "revision mismatch")
        for x in r["excerpts"]:
            text = files[x["path"]].splitlines()
            require(
                x["revision"] == revisions[x["path"].split("/")[0]]
                and 1 <= x["start"] <= x["end"] <= len(text)
                and "\n".join(text[x["start"] - 1 : x["end"]]).startswith(x["text"])
                and len(x["text"].splitlines()) == x["end"] - x["start"] + 1,
                "stale excerpt",
            )
        grade = grades[digest(r)]
        label = labels[r["id"]]
        require(grade["witness"] == digest(label["witness"]), "missing replay evidence")
        for finding in r["findings"]:
            for e in finding["evidence"]:
                require(
                    e["revision"] == revisions[e["path"].split("/")[0]]
                    and e["line"] > 0
                    and files[e["path"]].splitlines()[e["line"] - 1] == e["quote"],
                    "stale citation",
                )
            match = grade["claims"][finding["id"]]
            if match["reproduced"]:
                require(
                    label["kind"] != "clean" and match["cause"] == label["cause"],
                    "unexpected defect requires adjudication",
                )
            verified.append(
                {
                    "id": r["id"],
                    "arm": r["arm"],
                    "claim": finding["id"],
                    "state": "verified"
                    if match["reproduced"]
                    else "refuted"
                    if match.get("contradicted")
                    else "candidate",
                }
            )
    return verified
