"""Development-only version matrix. Trusted checks never run reviewed source."""

import difflib
import json
import os
import subprocess

from .index import Graph, digest, require, snapshot
from .witness import booking


def commit(root, name, files, parent=None):
    repo = root / name
    if not repo.exists():
        subprocess.run(["git", "init", "-q", repo], check=True)
    env = {**os.environ}
    for role in ("AUTHOR", "COMMITTER"):
        env.update(
            {
                "GIT_" + role + "_NAME": "Lab",
                "GIT_" + role + "_EMAIL": "lab@example.invalid",
                "GIT_" + role + "_DATE": "2026-01-01T00:00:00Z",
            }
        )

    def run(*args, data=b""):
        return (
            subprocess.check_output(["git", "-C", repo, *args], env=env, input=data)
            .decode()
            .strip()
        )

    entries = []
    for path, source in sorted(files.items()):
        blob = run("hash-object", "-w", "--stdin", data=source.encode())
        entries.append(f"100644 blob {blob}\t{path}\n")
    tree = run("mktree", data="".join(entries).encode())
    rev = run(
        "commit-tree",
        tree,
        *(["-p", parent] if parent else []),
        "-m",
        "Service snapshot",
    )
    run("update-ref", "refs/lab/" + rev, rev)
    return rev


def service(root, name, path, old, new, active=True):
    build = (
        {"package.json": json.dumps({"name": name, "version": "1.0.0"})}
        if path.endswith(".js")
        else {
            "build.gradle": "plugins { id 'java' }\nsourceSets.main.java.srcDirs = ['.']\n"
        }
    )
    rev = commit(root, name, {path: old, **build})
    if old != new:
        rev = commit(root, name, {path: new, **build}, rev)
    return {"revision": rev, "paths": [path, *build], "active": active}


def matrix(root):
    for event in (False, True):
        channel = "booking.accepted.v1" if event else "/v1/reserve"
        for version, migrated, bridge, active in [
            (0, 0, 0, True),
            (1, 0, 0, True),
            (1, 0, 1, True),
            (1, 1, 0, True),
            (1, 0, 0, False),
            (1, 0, 0, None),
        ]:

            def supplier(key, event=event, channel=channel):
                return f'''import java.util.Map;
class Booking {{
    // {"Publish" if event else "POST"} paid booking. The response must carry the durable reference.
    Map<String,String> reserve(String paidId) {{
        String channel = "{channel}";
        return Map.of("{key}", paidId);
    }}
}}
'''

            def gateway(adapt, channel=channel):
                return f'''import java.util.Map;
class Relay {{
    Map<String,String> forward(Map<String,String> message) {{
        String channel = "{channel}";
        return {'Map.of("reservationId", message.get("holdId"))' if adapt else "message"};
    }}
}}
'''

            def consumer(key, event=event, channel=channel):
                return f'''// Every paid checkout must confirm its booking using the returned reference.
function checkout(bus, confirm) {{
    const message = bus.{"subscribe" if event else "post"}("{channel}");
    if (!message.{key}) return "confirmation failed";
    return confirm(message.{key});
}}
'''

            sender = supplier("holdId" if version else "reservationId")
            client = consumer("holdId" if migrated else "reservationId")
            repos = {
                "booking": service(
                    root, "booking", "Booking.java", supplier("reservationId"), sender
                ),
                "relay": service(
                    root, "relay", "Relay.java", gateway(False), gateway(bridge)
                ),
                "checkout": service(
                    root,
                    "checkout",
                    "checkout.js",
                    consumer("reservationId"),
                    client,
                    active,
                ),
                "archive": service(
                    root,
                    "archive",
                    "archive.js",
                    consumer("legacyId"),
                    consumer("legacyId"),
                    False,
                ),
            }
            for reverse in (False, True):
                path = "checkout/checkout.js" if reverse else "booking/Booking.java"
                before, after = (
                    (consumer("reservationId"), client)
                    if reverse
                    else (supplier("reservationId"), sender)
                )
                case = {
                    "target": path,
                    "line": 4,
                    "repos": repos,
                    "diff": "".join(
                        difflib.unified_diff(
                            before.splitlines(True), after.splitlines(True), path, path
                        )
                    ),
                    "deployment": "The relay forwards all booking responses to active subscribers before confirmation. Unknown active status means deployment is unresolved.",
                }
                yield (
                    case,
                    {
                        "event": event,
                        "version": version,
                        "migrated": migrated,
                        "bridge": bridge,
                        "active": active,
                        "reverse": reverse,
                    },
                )


def reference(f):
    if f["active"] is None:
        return "uncertain"
    if not f["active"]:
        return "clean"
    response = {("reservationId", "holdId")[f["version"]]: "B-123"}
    wire = json.loads(json.dumps(response))
    if f["bridge"]:
        wire = {"reservationId": wire["holdId"]}
    return (
        "clean"
        if wire.get(("reservationId", "holdId")[f["migrated"]]) == "B-123"
        else "bug"
    )


def replay(root, db):
    rows = []
    for case, fixture in matrix(root):
        files = snapshot(root, case)
        graph = Graph(db, case, files)
        try:
            p = graph.packet()
            checked = booking(case, files)
            require(
                checked["verdict"] == reference(fixture),
                "wire replay differs from reference",
            )
            decision = graph.get("decisions", graph.key)
            if decision is not None:
                require(decision == checked, "stale decision")
            else:
                graph.put("decisions", graph.key, checked)
                graph.conn.commit()
            names = {x["path"].split("/")[0] for x in p}
            require(
                "archive" not in names and "relay" in names,
                "inactive or missing adapter",
            )
            if fixture["active"] is True:
                require({"booking", "checkout"} <= names, "lost endpoint")
            rows.append(
                {
                    "case": digest(case),
                    "expected": reference(fixture),
                    "check": checked,
                    "reused": decision is not None,
                    "fixture": fixture,
                    "stats": graph.stats,
                    "path": [x["path"] for x in p],
                    "key": graph.key,
                }
            )
        finally:
            graph.close()
    return rows
