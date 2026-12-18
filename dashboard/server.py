import ipaddress
import json
import os
import subprocess
import threading

from flask import Flask, abort, jsonify, request
from waitress import serve

import pi_harness as pi

from .indexer import Index
from .jobs import Queue, QueueChanged
from .reviewer import PRIORITIES, configured


def models():
    try:
        provider = json.loads((pi.AGENT / "models.json").read_text())["providers"]["nvidia"]
        if provider["baseUrl"] == pi.API:
            return [m["id"] for m in provider["models"] if isinstance(m["id"], str) and m["id"].strip()]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


def create_app(db=None, index=None, runner=None):
    app = Flask(__name__, static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 2048
    index = index or Index(pi.REPO)
    revision = subprocess.check_output(["git", "-C", index.repo, "rev-parse", "HEAD"], text=True).strip()
    queue = Queue(
        db or pi.ROOT / "private/reviews.sqlite3",
        index,
        revision=revision,
        **({"runner": runner} if runner else {}),
    )
    app.extensions["queue"] = queue
    if os.environ.get("TRACE_EXPERIMENTS") == "1":
        from .experiments import install
        install(app)
    # Only a separately selected public example can be served on the LAN.
    # Never forward operator controls or the local enterprise database.
    example = os.environ.get("TRACE_PUBLIC_STUDY")
    if example:
        from lab.enterprise.monitor import pages

        app.register_blueprint(pages(example, example=True), url_prefix="/enterprise")
    probe_lock = threading.Lock()
    metadata = {
        "publicStudy": bool(example),
        "experiments": os.environ.get("TRACE_EXPERIMENTS") == "1",
        "functions": index.functions,
        "clusters": list(index.clusters.values()),
        "digest": index.digest,
        "inputDigest": index.input_digest,
        "revision": revision,
        "priorities": PRIORITIES,
        "default": pi.DEFAULT,
        "probeTimeout": pi.PROBE_TIMEOUT,
    }

    @app.before_request
    def restrict():
        ip = ipaddress.ip_address(request.remote_addr)
        if not (ip.is_loopback or ip.is_private):
            abort(403)
        if request.method == "POST" and (
            not request.is_json
            or request.headers.get("X-Review-UI") != "1"
            or request.headers.get("Origin") != request.host_url.rstrip("/")
        ):
            abort(403)
        # Function IDs, line numbers and job IDs belong to one particular index.
        snapshot = request.headers.get("X-Snapshot")
        bound = request.method == "POST" or request.endpoint in ("function", "source", "detail")
        polling = request.endpoint == "status" and ("version" in request.args or snapshot is not None)
        inputs = request.headers.get("X-Review-Inputs", index.input_digest)
        if (bound or polling) and (snapshot != index.digest or inputs != index.input_digest):
            return jsonify(error="The code index changed. Reloading the map.", code="index_changed"), 409

    @app.after_request
    def headers(res):
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Cache-Control"] = "no-store" if request.path.startswith(("/api/", "/enterprise/")) else "no-cache"
        return res

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/api/index")
    def catalog():
        return jsonify(metadata)

    @app.get("/api/status")
    def status():
        ready, choices = configured(), models()
        if request.args.get("version", type=int) == queue.version:
            return jsonify(digest=index.digest, ready=ready, models=choices)
        return jsonify(digest=index.digest, ready=ready, models=choices, **queue.snapshot())

    @app.get("/api/function/<int:fid>")
    def function(fid):
        if fid >= len(index.functions):
            abort(404)
        return jsonify(source=index.snippet(fid), **index.context(fid))

    @app.get("/api/source")
    def source():
        path = request.args.get("path")
        if path not in index.files:
            abort(404)
        return jsonify(lines=index.files[path])

    @app.get("/api/job/<int:jid>")
    def detail(jid):
        return jsonify(queue.detail(jid))

    @app.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(QueueChanged)
    def queue_changed(error):
        return jsonify(error=str(error), code="queue_changed"), 409

    @app.post("/api/<action>")
    def control(action):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        model = data.get("model", pi.DEFAULT)
        fid = data.get("fid")
        if fid is not None and (type(fid) != int or not 0 <= fid < len(index.functions)):
            abort(400)
        if action in ("random", "queue", "probe") and model not in models():
            raise ValueError("Configure this model in Pi on the host first.")
        if action == "probe":
            if not configured():
                raise ValueError("Configure NVIDIA on the host first.")
            if not probe_lock.acquire(blocking=False):
                raise ValueError("A connection test is already in progress.")
            try:
                probe = subprocess.run(
                    [str(pi.ROOT / "pi-review"), "test", "--model", model],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=pi.PROBE_TIMEOUT + 5,
                    stdin=subprocess.DEVNULL,
                )
                if probe.returncode:
                    # Only map known exit codes to fixed messages. Never send provider text to the LAN.
                    status = 504 if probe.returncode == 26 else 502
                    return jsonify(
                        error=pi.PROBE_ERRORS.get(probe.returncode, pi.PROBE_ERRORS[29])
                    ), status
                return jsonify(ok=True)
            except subprocess.TimeoutExpired:
                return jsonify(error="The Pi launcher stopped responding. Check the host service."), 504
            except OSError:
                return jsonify(error="The host could not start Pi. Check the Pi installation."), 500
            finally:
                probe_lock.release()
        if action == "random":
            return jsonify(fid=queue.random(model, fid))
        if action == "queue":
            count = data.get("count", 1)
            if type(count) != int or count not in (1, 5, 10, 25) or (fid is not None and count != 1):
                abort(400)
            queue.add(model, fid, count, intent=data.get("intent", "hold"))
        elif action == "start":
            if not models():
                raise ValueError("No models are available. Check Pi settings before starting the queue.")
            queue.start()
        elif action == "pause":
            queue.pause()
        elif action == "cancel" and type(data.get("id")) == int:
            queue.cancel(data["id"])
        else:
            abort(404)
        return jsonify(ok=True)

    return app


if __name__ == "__main__":
    os.umask(0o077)
    serve(
        create_app(),
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        threads=6,
        max_request_body_size=4096,
        channel_timeout=pi.PROBE_TIMEOUT + 15,
    )
