"""Loopback-only operator console bound to one operator-selected configuration."""

import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from flask import Flask, abort, request

from .catalog import connect


def app_for(db, config, port):
    from .__main__ import apply

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 8_000_000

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

    @app.get("/")
    def home():
        return Path(__file__).with_name("console.html").read_text()

    @app.post("/api/<op>")
    def operate(op):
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
            with closing(connect(db)) as conn:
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


def serve(db, config, port):
    from waitress import serve as listen

    print(f"Open http://127.0.0.1:{port}", flush=True)
    listen(app_for(db, config, port), host="127.0.0.1", port=port)
