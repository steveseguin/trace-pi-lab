"""One tool-free local or hosted request. No redirects or implicit retries."""

import hashlib
import http.client
import json
import socket
import threading
import time
from contextlib import closing, contextmanager, suppress
from dataclasses import asdict
from datetime import UTC, datetime

from lab import engine
from lab.output import parse, unique_items
from lab.v2.index import require

from . import chat_packet, nvidia, pricing
from .catalog import validate_local_model


def request_body(model, effort, prompt, limit):
    require(effort in engine.PACKET_MODELS.get(model, ()), "Invalid OpenAI profile")
    require(type(limit) is int and 1 <= limit <= 12288, "Invalid output cap")
    reasoning = effort != "default"
    # Preserve field order for byte-level comparison with Pi 1.10.0.
    payload = {
        "model": model,
        "input": [
            {
                "role": "developer" if reasoning else "system",
                "content": engine.SHORT_SYSTEM,
            },
            {"role": "user", "content": [{"type": "input_text", "text": prompt}]},
        ],
        "stream": True,
        "store": False,
        "max_output_tokens": limit,
    }
    if reasoning:
        payload.update(
            reasoning={"effort": effort}, include=["reasoning.encrypted_content"]
        )
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()


def meter(usage):
    inputs, outputs, total = (
        usage[k] for k in ("input_tokens", "output_tokens", "total_tokens")
    )
    details = usage.get("input_tokens_details") or {}
    read = details.get("cached_tokens", 0)
    write = details.get("cache_write_tokens", 0)
    reasoning = (usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0)
    require(
        all(
            type(v) is int and v >= 0
            for v in (inputs, outputs, total, read, write, reasoning)
        )
        and inputs + outputs == total > 0
        and inputs >= read + write
        and outputs >= reasoning,
        "Invalid provider meter",
    )
    return {
        "tokens": total,
        "inputTokens": inputs - read - write,
        "outputTokens": outputs,
        "cached": read,
        "cacheWriteTokens": write,
        "reasoningTokens": reasoning,
        "peakTurnTokens": total,
    }


def terminal(stream, deadline):
    # Responses sends single-line data events. Read only the terminal envelope.
    # Never concatenate deltas, reasoning text or partial messages into an answer.
    left = 8 * 1024 * 1024
    while left > 0:
        if time.monotonic() >= deadline:
            raise TimeoutError
        line = stream.readline(left + 1)
        if not line or len(line) > left:
            break
        left -= len(line)
        if not line.startswith(b"data:"):
            continue
        event = json.loads(line[5:])
        kind = event["type"]
        if kind in ("response.completed", "response.incomplete", "response.failed"):
            response = event["response"]
            require(
                kind == "response." + response["status"], "Mismatched terminal event"
            )
            return response
        if kind == "error":
            return {"status": "failed", "error": event}
    raise ValueError("No complete provider event")


@contextmanager
def bounded_connection(conn, deadline):
    """Apply a wall-clock limit even when the peer keeps sending small chunks."""
    with closing(conn):
        conn.connect()
        if time.monotonic() >= deadline:
            raise TimeoutError
        # Idle timeouts alone cannot bound a stream that keeps sending deltas.
        sock = conn.sock

        def expire():
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

        timer = threading.Timer(deadline - time.monotonic(), expire)
        timer.daemon = True
        timer.start()
        try:
            yield conn
        finally:
            timer.cancel()


def exchange(body, key, deadline, idle, metrics, *, chat=False, local_port=None):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json" if chat else "text/event-stream",
    }
    timeout = min(remaining, idle)
    if local_port is not None:
        require(
            chat
            and key is None
            and type(local_port) is int
            and 1 <= local_port <= 65535,
            "Invalid local transport",
        )
        connection = http.client.HTTPConnection(
            "127.0.0.1", local_port, timeout=timeout
        )
    else:
        host = "integrate.api.nvidia.com" if chat else "api.openai.com"
        headers["Authorization"] = "Bearer " + key
        connection = http.client.HTTPSConnection(host, timeout=timeout)
    with bounded_connection(connection, deadline) as conn:
        conn.request(
            "POST",
            "/v1/chat/completions" if chat else "/v1/responses",
            body,
            headers,
        )
        with conn.getresponse() as response:
            metrics.update(httpResponses=1, turns=1, lastStatus=response.status)
            if response.status != 200:
                retry = response.getheader("Retry-After", "")
                if retry.isdecimal() and len(retry) <= 9:
                    metrics["retryAfter"] = int(retry)
                detail = response.read(65536).decode(errors="replace")
                return {
                    "status": "failed",
                    "error": str(response.status) + " " + detail,
                }
            if chat:
                raw = response.read(8 * 1024 * 1024 + 1)
                require(len(raw) <= 8 * 1024 * 1024, "Oversized chat response")
                return chat_packet.completion(
                    json.loads(raw, object_pairs_hook=unique_items),
                    json.loads(body)["model"],
                )
            return terminal(response, deadline)


def trial(
    work,
    prompt,
    until,
    budget,
    *,
    model,
    packet_only=False,
    luna_effort=None,
    local_port=None,
    context_window=None,
    nvidia_packet=False,
    sampling=None,
    observer=None,
):
    require(
        packet_only and budget.tools == 0 and budget.turns == 1,
        "Expected a single tool-free packet",
    )
    start = time.monotonic()
    deadline = start + min(budget.seconds, until - time.time())
    local = local_port is not None
    if local:
        require(
            type(local_port) is int
            and 1 <= local_port <= 65535
            and not nvidia_packet
            and luna_effort is None
            and sampling is None,
            "Use a local port without hosted settings",
        )
        validate_local_model(model)
        require(
            context_window is None
            or type(context_window) is int
            and 1024 <= context_window <= 10000000,
            "Invalid local context window",
        )
        window = context_window
        key = None
        body = chat_packet.encode(model, prompt, budget.output, {})
    elif nvidia_packet:
        require(luna_effort is None, "Choose one provider")
        body = nvidia.request_body(model, prompt, budget.output, sampling)
        key = nvidia.key()
        window = None  # No verified context length for arbitrary catalog profiles.
    else:
        require(sampling is None, "Invalid OpenAI sampling settings")
        body = request_body(model, luna_effort, prompt, budget.output)
        key = engine.openai_key()
        window = engine.OPENAI_WINDOWS[model]
    metrics = {
        "worker": "direct",
        "contextWindow": window,
        "peakTurnTokens": 0,
        "contextLimitHits": 0,
        "compactPacket": False,
        "compactions": 0,
        "compactionFailures": 0,
        "compactionTokens": 0,
        "compactionUnmetered": False,
        "tokensBeforeCompaction": None,
        "estimatedTokensAfter": None,
        "format": "none",
        "answerCharacters": 0,
        "turns": 0,
        "httpResponses": 0,
        "lastStatus": 0,
        "retryAfter": 0,
        "tools": {},
        "opened": 0,
        "skillRead": False,
        "errors": 0,
        "repeated": 0,
        "tokens": 0,
        "inputTokens": 0,
        "outputTokens": 0,
        "cached": 0,
        "cacheWriteTokens": 0,
        "reasoningTokens": 0,
        "budget": asdict(budget),
        "promptHash": hashlib.sha256(prompt.encode()).hexdigest(),
        "requestHash": hashlib.sha256(body).hexdigest(),
    }
    if not nvidia_packet and not local:
        metrics["pricingAsOf"] = pricing.AS_OF
    reply = None
    try:
        options = {"chat": True} if nvidia_packet or local else {}
        if local:
            options["local_port"] = local_port
        response = exchange(body, key, deadline, budget.idle, metrics, **options)
        if response.get("usage"):
            metrics.update(meter(response["usage"]))
        if response["status"] == "model_mismatch":
            status = "model_mismatch"
        elif response["status"] == "failed":
            status = engine.category(str(response.get("error")))
        elif not metrics["tokens"]:
            status = "unmetered"
        elif (
            window
            and (
                metrics["tokens"]
                if local
                else metrics["tokens"] - metrics["outputTokens"]
            )
            > window
        ):
            status = "context_limit"
        elif metrics["outputTokens"] > budget.output:
            status = "length"
        elif response["status"] == "incomplete":
            status = (
                "length"
                if (response.get("incomplete_details") or {}).get("reason")
                == "max_output_tokens"
                else "incomplete"
            )
        elif response["status"] != "completed" or time.monotonic() >= deadline:
            status = "timeout"
        else:
            messages = [m for m in response["output"] if m["type"] != "reasoning"]
            require(
                len(messages) == 1
                and messages[0]["type"] == "message"
                and messages[0]["role"] == "assistant"
                and messages[0]["status"] == "completed",
                "Unexpected response",
            )
            parts = messages[0]["content"]
            require(
                all(p["type"] == "output_text" for p in parts), "Unexpected response"
            )
            text = "".join(p["text"] for p in parts)
            require(key is None or key not in text, "Unexpected response")
            metrics["format"], reply = (observer.parse if observer else parse)(text)
            metrics["answerCharacters"] = len(text)
            status = "ok" if reply else "format"
    except TimeoutError:
        status = "timeout"
    except (OSError, http.client.HTTPException):
        status = "network"
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        status = "provider"
    if time.monotonic() >= deadline:
        status, reply = "timeout", None
    metrics.update(
        status=status,
        contextLimitHits=int(status == "context_limit"),
        completedAt=datetime.now(UTC).isoformat(timespec="seconds"),
        seconds=round(time.monotonic() - start, 3),
        estimatedNanoUsd=None
        if local or nvidia_packet
        else pricing.estimate(model, metrics),
    )
    return metrics, reply
