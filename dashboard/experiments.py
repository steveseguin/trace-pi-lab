"""Opt-in view of local experiment ledgers. Never starts paid model work."""

from flask import jsonify, request

from lab.v2 import campaign as cp
from lab.v2.index import require


def install(app):
    def locate(name):
        path = cp.folder(name)
        require(
            not path.is_symlink() and (path / "state.json").is_file(),
            "campaign not found",
        )
        return path

    @app.get("/experiments")
    def experiments():
        return app.send_static_file("experiments.html")

    @app.get("/api/experiments")
    def campaigns():
        return jsonify(
            [
                cp.summary(locate(p.name))
                for p in sorted(cp.ROOT.glob("*/"))
                if (p / "state.json").is_file()
            ]
        )

    @app.get("/api/experiments/<name>")
    def evidence(name):
        return jsonify(cp.summary(locate(name), True))

    @app.post("/api/experiments/<name>")
    def action(name):
        path = locate(name)
        data = request.get_json()
        require(
            isinstance(data, dict)
            and data.get("lock") == cp.read(path / "state.json")["lock"],
            "campaign changed",
        )
        cp.control(path, data.get("action"))
        return jsonify(cp.summary(path))
