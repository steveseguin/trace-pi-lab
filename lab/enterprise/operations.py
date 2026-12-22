"""Background work for one local operator console.

The existing campaign owns inference, ledger writes, recovery and accounting.
Only the in-flight display and last batch summary live in memory. Restarting
the server never resumes inference without a new explicit request.
"""

import json
import threading
import time
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from lab.v2.index import require

from . import campaign, challenge, sweep
from .catalog import connect, pin, refresh
from .runner import coordinator

# Defaults, lower and upper bounds. Keep a new run small by default.
LIMITS = {
    "workers": (1, 1, 32),
    "count": (1, 1, 2_000_000),
    "seconds": (180, 1, 86400),
    "tokens": (sweep.RESERVE, sweep.RESERVE, 2_000_000_000),
    "max_failures": (3, 0, 1000),
    "starts_per_minute": (0, 0, 60000),
    "output_tokens": (4096, 1, 12288),
    "recover_output": (0, 0, 12288),
}


def settings_for(action, generation, options):
    require(
        action in ("refresh", "prepare", "audit", "run", "leads"), "unknown job action"
    )
    if action != "refresh":
        require(
            isinstance(generation, str) and 0 < len(generation) <= 64,
            "select the active generation",
        )
    if action == "leads":
        batch = options.pop("batch", None)
        mode = options.pop("mode", None)
        sample = options.pop("sample", 0)
        disputed = options.pop("disputed", False)
        require(
            isinstance(batch, str)
            and len(batch) == 64
            and mode in ("blind", "verify", "challenge"),
            "Choose a report and review mode.",
        )
        require(
            type(sample) is int
            and 0 <= sample <= 20000
            and type(disputed) is bool
            and (not disputed or mode == "challenge"),
            "Invalid review selection.",
        )
        settings = settings_for("run", generation, options)
        settings.pop("recover_output")
        settings.pop("collect_docs")
        settings.pop("use_docs")
        return dict(settings, batch=batch, mode=mode, sample=sample, disputed=disputed)
    if action != "run":
        require(not options, "unexpected processing options")
        return {}
    require(options.pop("live", None) is True, "confirm local inference first")
    direct_worker = options.pop("direct_worker", False)
    require(type(direct_worker) is bool, "Invalid local worker selection.")
    collect_docs = options.pop("collect_docs", True)
    use_docs = options.pop("use_docs", False)
    require(
        type(collect_docs) is bool and type(use_docs) is bool,
        "Invalid documentation preference.",
    )
    require(not options.keys() - LIMITS.keys(), "unknown processing option")
    settings = dict(
        collect_docs=collect_docs, use_docs=use_docs, direct_worker=direct_worker
    )
    for name, (default, low, high) in LIMITS.items():
        value = options.get(name, default)
        require(type(value) is int and low <= value <= high, f"invalid {name} limit")
        settings[name] = value
    require(
        not settings["recover_output"]
        or settings["recover_output"] >= settings["output_tokens"],
        "recovery output must be at least as large as the initial reply limit",
    )
    return settings


def queue_info(name, links):
    return {"pass": name, "scope": "links" if links else "source"}


@coordinator
def preprocess(conn, *, live, operator, action):
    # Use the live coordinator lock to exclude an active CLI run. These paths
    # only read the selected manifest, index source and replay local checks.
    if action == "refresh":
        operator.update(stage="Indexing pinned files")
        config = json.loads(operator.config.read_text())
        root = operator.config.parent / config["root"]
        result = refresh(conn, root, config)
        operator.update(generation=result["generation"])
    gen = pin(conn)[0]
    operator.check(conn, gen)
    audits = []
    for name in sweep.PASSES:
        for links in (False, True):
            operator.preparing(name, links)
            plan = sweep.setup(conn, gen, links, name)
            if action == "audit":
                info = queue_info(name, links)
                operator.update(stage=f"Auditing {name} {info['scope']}")
                verify = sweep.audit_links if links else sweep.audit
                audits.append(
                    {
                        **info,
                        **verify(conn, gen, plan),
                        "challengeHashesChecked": challenge.audit(conn, gen, plan),
                    }
                )
                operator.update(audit=list(audits))
    require(pin(conn)[0] == gen, "generation changed during preparation")


class Operations:
    def __init__(self, db, config, *, trial=None):
        self.db = db
        self.config = Path(config).resolve()
        self.trial = trial
        self._lock = threading.Lock()
        self._busy = False
        self._job = None
        self.pause_requested = threading.Event()

    @contextmanager
    def idle(self):
        """Reserve the console for another writer, e.g. a configuration edit."""
        with self._lock:
            require(not self._busy, "another operation is in progress")
            self._busy = True
        try:
            yield
        finally:
            with self._lock:
                self._busy = False

    def snapshot(self):
        with self._lock:
            return {"job": deepcopy(self._job)}

    def update(self, **changes):
        with self._lock:
            self._job.update(changes)

    def start(self, action, generation=None, **options):
        settings = settings_for(action, generation, options)
        with self._lock:
            require(not self._busy, "another operation is in progress")
            self._busy = True
            self.pause_requested.clear()
            self._job = {
                "id": uuid4().hex,
                "action": action,
                "generation": None if action == "refresh" else generation,
                "state": "running",
                "stage": "Starting",
                "started": time.time(),
                "finished": None,
                "settings": settings,
                "error": None,
                "stop": None,
                "attempted": 0,
                "tokens": 0,
                "active": [],
                "recent": [],
                "audit": [],
            }
            try:
                threading.Thread(
                    target=self._worker,
                    args=(action, settings),
                    daemon=True,
                    name="trace-operator",
                ).start()
            except RuntimeError:
                self._busy = False
                self._job.update(
                    state="failed", error="Could not start worker", finished=time.time()
                )
                raise
            return deepcopy(self._job)

    def pause(self, id):
        with self._lock:
            job = self._job
            require(
                job
                and job["id"] == id
                and job["action"] in ("run", "leads")
                and job["state"] in ("running", "pausing"),
                "no matching active review",
            )
            self.pause_requested.set()
            job["state"] = "pausing"
            return deepcopy(job)

    def _worker(self, action, settings):
        stop = "complete"
        error = None
        try:
            with closing(connect(self.db)) as conn:
                if action in ("run", "leads"):
                    limits = dict(settings)
                    if action == "leads":
                        from .replay import run

                        result = run(
                            conn, live=True, observer=self, trial=self.trial, **limits
                        )
                        stop = result["batchResult"]["stop"]
                        self.update(
                            reused=result["reused"], remaining=result["remaining"]
                        )
                    else:
                        result = campaign.apply(
                            conn, live=True, observer=self, trial=self.trial, **limits
                        )
                        stop = result["batch"]["stop"]
                    if stop == "incomplete accounting":
                        error = "A call returned without confirmed token usage. Check the endpoint and usage before continuing."
                    elif stop == "model mismatch":
                        error = "The server returned another model ID. List models again in Setup & Pi."
                    elif stop == "failure limit":
                        error = "Consecutive failure limit reached. Inspect recent calls and model settings before continuing."
                    elif stop == "generation changed":
                        error = (
                            "The active generation changed. Reload before reviewing."
                        )
                else:
                    preprocess(conn, live=True, operator=self, action=action)
        except (
            Exception,
            SystemExit,
        ) as exc:  # noqa: BLE001 - always release the console and report failures
            # Do not return provider responses, arbitrary subprocess arguments
            # or raw exception traces in an operator snapshot.
            error = str(exc)[:300] if isinstance(exc, ValueError) else ""
            if not error:
                error = f"{type(exc).__name__} during {self._job['stage']}. Check the configuration and source checkout."
            stop = "error"
        finally:
            with self._lock:
                if error:
                    state = "failed"
                elif self.pause_requested.is_set():
                    state = "paused"
                    stop = "paused"
                else:
                    state = "done"
                self._job.update(
                    state=state, finished=time.time(), stop=stop, error=error, active=[]
                )
                self._busy = False

    def check(self, conn, gen):
        """Validate under the same database lease as campaign admission."""
        require(
            gen == self._job["generation"],
            "the active generation changed, reload the dashboard",
        )
        if self._job["action"] not in ("run", "leads"):
            return
        manifest = pin(conn, gen)[1]
        config = json.loads(self.config.read_text())
        config.pop("root", None)
        require(
            config == manifest,
            "inventory differs from the index, refresh before reviewing",
        )
        profile = manifest.get("profile", {})
        require(
            profile.get("provider", "local") == "local",
            "dashboard inference is local only",
        )
        model = profile.get("model")
        require(
            isinstance(model, str) and model.strip(), "configure a local model first"
        )

    def preparing(self, name, links):
        self.update(stage=f"Preparing {name} {'links' if links else 'source'}")

    def reviewing(self, plans, recover):
        self._queues = {plan: queue_info(*key) for key, plan in plans.items()}
        self.update(
            stage="Retrying incomplete replies" if recover else "Reviewing pending work"
        )

    def admitted(self, row):
        with self._lock:
            self._job["active"].append(
                {
                    **self._queues[row["plan"]],
                    **{
                        key: row[key]
                        for key in ("plan", "job", "path", "first", "last")
                    },
                    "attempt": row["tries"] + 1,
                    "started": time.time(),
                }
            )

    def completed(self, row, result):
        metrics = result.get("metrics", {})
        tokens = metrics.get("tokens", 0)
        with self._lock:
            job = self._job
            item = next(
                task
                for task in job["active"]
                if task["plan"] == row["plan"] and task["job"] == row["job"]
            )
            job["active"].remove(item)
            job["attempted"] += 1
            job["tokens"] += tokens
            item.update(
                verdict=result["verdict"],
                tokens=tokens,
                metered=result["metered"],
                seconds=round(time.time() - item["started"], 3),
                status=metrics.get("status"),
                error=result.get("validation") or result.get("error"),
            )
            job["recent"].insert(0, item)
            del job["recent"][32:]
