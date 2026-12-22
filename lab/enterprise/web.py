"""Loopback-only operator console bound to one operator-selected configuration."""

import errno
import json
import sqlite3
import subprocess
import sys
from contextlib import closing, nullcontext
from pathlib import Path

from flask import Flask, abort, request

from . import (
    decisions,
    doc_index,
    doc_notes,
    guide,
    lead_report,
    leads,
    manual_web,
    score_exchange,
    source_map,
)
from .catalog import connect, pin
from .monitor import pages, reader
from .operations import Operations
from .settings import profile, save_profile


def app_for(db, config, port, *, direct=False):
    from .__main__ import apply

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 8_000_000

    db, config = Path(db), Path(config)
    db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    connect(db).close()
    ops = Operations(db, config)
    app.register_blueprint(pages(db))
    manual_web.register(app, db, config, ops)

    @app.before_request
    def boundary():
        if request.host != f"127.0.0.1:{port}":
            abort(403)
        if request.method == "POST" and (
            request.headers.get("X-Trace") != "local"
            or request.headers.get("Origin") != f"http://{request.host}"
        ):
            abort(403)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.get("/advanced")
    def advanced():
        return Path(__file__).with_name("advanced.html").read_text()

    @app.get("/studies/<name>")
    def study(name):
        if name not in {
            "model-study", "swarm", "passes", "expand", "guide-study",
            "harness-study", "ninja-history", "inkling-history",
        }:
            abort(404)
        report = Path(__file__).resolve().parents[2] / "results" / name / "index.html"
        return (
            report.read_text(),
            200,
            {
                "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            },
        )

    @app.get("/pulse")
    def pulse():
        return ops.snapshot()

    @app.get("/guide")
    def application_guide():
        params = request.args
        gen = params.get("generation")
        with reader(db) as conn:
            if "path" in params:
                if "line" in params:
                    return guide.excerpt(conn, gen, params["path"], int(params["line"]))
                return guide.page(conn, gen, params["path"])
            return guide.summary(
                conn,
                gen,
                params.get("search", ""),
                params.get("kind", "all"),
                int(params.get("offset", "0")),
            )

    @app.post("/guide/<action>")
    def guide_action(action):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with closing(connect(db)) as conn:
            if action == "decide":
                return doc_notes.decide(conn, **data)
            if action == "build":
                with ops.idle():
                    gen, _ = pin(conn, data.get("generation"))
                    return {"files": doc_index.build(conn, gen)}
        abort(404)

    @app.get("/outline")
    def outline_download():
        from flask import Response

        from . import outline

        gen = request.args.get("generation")
        with reader(db) as conn:
            pin(conn,gen)

        def stream():
            with reader(db) as conn:
                for line in outline.lines(conn,gen):
                    yield line+"\n"

        return Response(stream(), mimetype="text/markdown",
                        headers={"Content-Disposition": "attachment; filename=trace-outline.md"})

    @app.get("/leads")
    def findings():
        a = request.args
        with reader(db) as conn:
            if a.get("issue"):
                return lead_report.detail(conn, a.get("batch"), a["issue"])
            return lead_report.report(
                conn,
                batch=a.get("batch"),
                sample=int(a.get("sample", "0")),
                offset=int(a.get("offset", "0")),
                search=a.get("search", ""),
                kind=a.get("kind", "all"),
                full=a.get("export") == "1",
            )

    @app.post("/leads/<action>")
    def update_findings(action):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with ops.idle(), closing(connect(db)) as conn:
            if action == "grade":
                return lead_report.grade(conn, **data)
            if action in ("preview", "import"):
                if (
                    not data.get("generation")
                    or action == "import"
                    and not data.get("expected")
                ):
                    raise ValueError(
                        "Preview this report against the indexed snapshot first."
                    )
                return leads.ingest(conn, preview=action == "preview", **data)
        abort(404)

    @app.post("/scores/<action>")
    def share(action):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with closing(connect(db)) as conn:
            if action == "export":
                return score_exchange.export(conn)
            if action == "publish":
                return score_exchange.export(conn, publish=True, expected=data)
            if action == "forget":
                return score_exchange.remove(conn, data.get("source"))
            if action in ("preview", "import"):
                doc = score_exchange.decode(data.get("text"))
                change = score_exchange.receive(conn, doc, preview=action == "preview")
                return {"action": change, "snapshot": doc}
        abort(404)

    @app.get("/scope")
    def scope():
        from .__main__ import load

        data = load(config)
        return {
            "deployment": data.get("deployment"),
            "repositories": [
                {"name": name, "revision": repo["revision"], "paths": repo["paths"]}
                for name, repo in data["repos"].items()
            ],
        }

    @app.get("/settings")
    def settings():
        return {**profile(config), "preferDirect": direct}

    @app.get("/source-files")
    def source_files():
        a = request.args
        with reader(db) as conn:
            return source_map.files(
                conn, a.get("generation"), a.get("pass"), a.get("search", ""),
                a.get("kind", "all"), a.get("after", ""),
            )

    @app.get("/source-chunk")
    def source_chunk():
        a = request.args
        with reader(db) as conn:
            return source_map.chunk(
                conn, a.get("generation"), a.get("pass"), a.get("path"),
                int(a.get("job", "0")),
            )

    @app.post("/decision")
    @app.post("/control")
    def decide():
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with closing(sqlite3.connect(db, timeout=5)) as conn:
            save = decisions.save_control if request.path == "/control" else decisions.save
            return save(conn, **data)

    @app.get("/coverage-files")
    def coverage_files():
        # The local operator can inspect omitted filenames. Keep them out of
        # both the public study and the periodically refreshed summary.
        generation = request.args.get("generation")
        with reader(db) as conn:
            row = conn.execute(
                "select metrics from live join builds on gen=id where gen=?",
                (generation,),
            ).fetchone()
        if not row:
            raise ValueError("Inventory changed. Refresh coverage and try again.")
        metrics = json.loads(row[0])
        return {
            "generation": generation,
            "parseFailures": metrics["failures"],
            "excluded": [
                f"{repo}/{path}"
                for repo, paths in metrics["excluded"].items()
                for path in paths
            ],
        }

    def invalid(error):
        return {"error": str(error) or "Invalid request"}, 400

    for kind in (
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error,
        OSError,
        subprocess.SubprocessError,
    ):
        app.register_error_handler(kind, invalid)

    @app.post("/control/<action>")
    def control(action):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        if action == "profile":
            with ops.idle():
                return save_profile(config, **data)
        if action == "local-models":
            from . import local_chat

            if set(data) != {"port"}:
                abort(400)
            return local_chat.models(data["port"])
        if action == "selfcheck":
            with ops.idle():
                run = subprocess.run(
                    [sys.executable, "-m", "lab.enterprise.selfcheck"],
                    capture_output=True,
                    timeout=90,
                    check=False,
                    text=True,
                )
                if run.returncode:
                    raise ValueError(
                        "Pi check failed. Run ./install.sh --check and .venv/bin/python -m lab.enterprise.selfcheck in the installation directory for details."
                    )
                return {
                    "message": "Pi completed the synthetic loopback review. Your configured model was not contacted."
                }
        if action == "pause":
            return ops.pause(data.get("id"))
        if action not in {"run", "leads", "audit", "prepare", "refresh"}:
            abort(404)
        return ops.start(action, **data)

    @app.post("/api/<op>")
    def operate(op):
        if op not in {
            "doctor",
            "init",
            "refresh",
            "coverage",
            "knowledge",
            "rollback",
            "report",
            "status",
            "verify",
            "query",
            "review",
            "explore",
            "pause",
            "resume",
        }:
            abort(404)
        body = request.get_json()
        if not isinstance(body, dict) or set(body) - {
            "policy",
            "tokens",
            "seconds",
            "seed",
            "count",
            "workers",
            "starts_per_minute",
            "pool_mib",
            "change",
            "run",
            "generation",
            "bundle",
            "path",
            "line",
            "term",
            "live",
            "memory",
            "challenge",
            "compact",
        }:
            abort(400)
        try:
            guard = (
                ops.idle()
                if op in {"init", "refresh", "rollback", "review", "explore", "resume"}
                else nullcontext()
            )
            with guard, closing(connect(db)) as conn:
                if op in {"explore", "review"} and body.get("live"):
                    settings = profile(config)
                    if (
                        not settings["model"]
                        or settings["provider"] != "local"
                        or settings["generation"] != pin(conn)[0]
                    ):
                        raise ValueError(
                            "Configure a local model and rebuild the matching inventory in Setup before live review."
                        )
                return apply(conn, op, config=config, **body)
        except (
            KeyError,
            ValueError,
            TypeError,
            sqlite3.Error,
            subprocess.CalledProcessError,
            OSError,
            SystemExit,
        ) as error:
            return {"error": str(error)}, 400

    return app


def serve(db, config, port, *, direct=False):
    from waitress import create_server

    if not 1 <= port <= 65535:
        raise ValueError("Choose a dashboard port between 1 and 65535.")
    try:
        server = create_server(
            app_for(db, config, port, direct=direct), host="127.0.0.1", port=port
        )
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            other = 8733 if port == 8732 else 8732
            retry = f"--port {other}"
            if (
                direct
                and Path(config) == Path("private/site.json")
                and Path(db) == Path("private/enterprise/trace.sqlite")
            ):
                retry = f"./trace serve --direct {retry}"
            raise ValueError(
                f"Dashboard port {port} is busy. Stop the other server or retry with {retry} and open that same port in your browser."
            ) from error
        raise
    print(
        f"Open http://127.0.0.1:{port}/{'#setup' if direct else ''} on this computer. Leave this terminal open. Press Ctrl+C to stop.",
        flush=True,
    )
    try:
        server.run()
    finally:
        server.close()
