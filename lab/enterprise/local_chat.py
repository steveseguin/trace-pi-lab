"""One small, non-streaming Chat Completions request to a loopback server."""

import http.client
import json
import time
from contextlib import contextmanager
from datetime import UTC, datetime

from lab import engine
from lab.output import parse, unique_items
from lab.v2.index import require

from . import direct
from .catalog import validate_local_model

MAX_BYTES = 3072
OUTPUT = 512


def encode(model, prompt):
    return json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "max_tokens": OUTPUT,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


@contextmanager
def connection(port, timeout=90):
    # Establish the loopback socket before reserving the scarce check slot.
    require(type(port) is int and 1 <= port <= 65535, "Set a valid local --port.")
    with direct.bounded_connection(
        http.client.HTTPConnection("127.0.0.1", port, timeout=2),
        time.monotonic() + timeout,
    ) as conn:
        conn.sock.settimeout(timeout)
        yield conn


def request(conn, metrics, body=None):
    # No redirects, proxies, API credentials or retries.
    if body:
        require(len(body) <= MAX_BYTES, "Oversized local check")
        conn.request(
            "POST",
            "/v1/chat/completions",
            body,
            {"Content-Type": "application/json"},
        )
    else:
        conn.request("GET", "/v1/models")
    with conn.getresponse() as response:
        metrics.update(httpResponses=1, turns=1, lastStatus=response.status)
        limit = 65536 if body else 1024 * 1024
        data = response.read(limit + 1)
        require(len(data) <= limit, "Local response too large")
        if response.status != 200:
            metrics["status"] = engine.category(
                str(response.status) + " " + data.decode(errors="replace")
            )
            raise ValueError(f"Local server returned HTTP {response.status}")
        return json.loads(data, object_pairs_hook=unique_items)


def models(port):
    try:
        with connection(port, 5) as conn:
            ids = [item["id"] for item in request(conn, {})["data"]]
        for model in ids:
            validate_local_model(model)
        return {"port": port, "models": ids}
    except (
        OSError,
        http.client.HTTPException,
        KeyError,
        TypeError,
        ValueError,
        RecursionError,
    ) as exc:
        raise ValueError(
            "Cannot read model IDs. Check the loopback port, tunnel and /v1/models support."
        ) from exc


def trial(work, prompt, until, budget, *, model, packet_only, local_port, conn):
    require(
        packet_only
        and conn.port == local_port
        and budget.output == OUTPUT
        and budget.tools == 0
        and budget.turns == 1,
        "Invalid local check",
    )
    start = time.monotonic()
    metrics = {"worker": "direct", "tokens": 0, "httpResponses": 0, "turns": 0}
    reply = None
    try:
        response = request(conn, metrics, encode(model, prompt))
        usage = response.get("usage") or {}
        if usage:
            metrics.update(
                direct.meter(
                    {
                        "input_tokens": usage["prompt_tokens"],
                        "output_tokens": usage["completion_tokens"],
                        "total_tokens": usage["total_tokens"],
                        "input_tokens_details": usage.get("prompt_tokens_details"),
                        "output_tokens_details": usage.get("completion_tokens_details"),
                    }
                )
            )
        if response.get("model") != model:
            status = "model_mismatch"
        elif not metrics["tokens"]:
            status = "unmetered"
        elif time.time() > until:
            status = "timeout"
        else:
            (choice,) = response["choices"]
            message = choice["message"]
            if choice["finish_reason"] == "length" or metrics["outputTokens"] > OUTPUT:
                status = "length"
            elif (
                choice["finish_reason"] != "stop"
                or message["role"] != "assistant"
                or message.get("tool_calls")
            ):
                status = "incomplete"
            else:
                metrics["format"], reply = parse(message["content"])
                status = "ok" if reply else "format"
    except TimeoutError:
        status = "timeout"
    except (OSError, http.client.HTTPException):
        status = "network"
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        status = metrics.get("status", "provider")
    metrics.update(
        status=status,
        contextLimitHits=int(status == "context_limit"),
        compactions=0,
        completedAt=datetime.now(UTC).isoformat(timespec="seconds"),
        seconds=round(time.monotonic() - start, 3),
    )
    return metrics, reply
