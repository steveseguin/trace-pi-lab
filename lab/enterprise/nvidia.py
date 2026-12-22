"""NVIDIA Build support for explicit, tool-free enterprise packets."""

import http.client
import json
import os
import re
import time
from pathlib import Path

import pi_harness as pi
from lab.v2.index import require

INKLING = ("thinkingmachines/inkling-2-mini", "thinkingmachines/inkling-2-small")


def validate(model):
    require(
        isinstance(model, str)
        and len(model) <= 200
        and re.fullmatch(r"[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*", model, re.ASCII)
        and "nvapi-" not in model.lower(),
        "Use the exact NVIDIA vendor/model ID. Run ./trace nvidia-models.",
    )


def key():
    default = pi.SECRET if pi.SECRET.exists() else Path.home() / ".secrets"
    path = Path(os.environ.get("TRACE_NVIDIA_KEY_FILE", default))
    try:
        return pi.load_key(path)
    except SystemExit as error:
        raise ValueError(
            "Set NVIDIA_API_KEY in an owner-only file (mode 600). "
            "Use TRACE_NVIDIA_KEY_FILE to select it."
        ) from error


def models():
    """Public catalog. No credential, inventory, or inference."""
    from .direct import bounded_connection

    try:
        with bounded_connection(
            http.client.HTTPSConnection("integrate.api.nvidia.com", timeout=10),
            time.monotonic() + 10,
        ) as conn:
            conn.request("GET", "/v1/models")
            with conn.getresponse() as reply:
                require(reply.status == 200, "NVIDIA catalog unavailable")
                raw = reply.read(1_048_577)
                require(len(raw) <= 1_048_576, "Oversized NVIDIA catalog")
                ids = sorted({row["id"] for row in json.loads(raw)["data"]})
        for model in ids:
            validate(model)
        return ids
    except (
        OSError,
        http.client.HTTPException,
        KeyError,
        TypeError,
        ValueError,
        RecursionError,
    ) as error:
        raise ValueError("Cannot read NVIDIA's public model catalog.") from error


def options(model, effort=None):
    validate(model)
    return {"nvidia_packet": True, "sampling": sampling(model, effort)}


def provider(model):
    validate(model)
    return {
        "api": "openai-completions",
        "baseUrl": pi.API,
        "apiKey": "${NVIDIA_API_KEY}",
        "headers": {"Accept": "text/event-stream"},
        "models": [
            {
                "id": model,
                "compat": {
                    "supportsUsageInStreaming": True,
                    "supportsReasoningEffort": False,
                    "supportsStore": False,
                    "maxTokensField": "max_tokens",
                },
            }
        ],
    }


def sampling(model, effort=None):
    # Do not send Nemotron-specific parameters to other vendors.
    require(
        effort is None or (model in INKLING and effort in ("low", "medium", "high")),
        "Explicit NVIDIA effort is supported for Inkling only (low, medium, high).",
    )
    if model in INKLING:
        return {"reasoning_effort": effort or "low", "temperature": 1, "top_p": 1}
    if model == pi.GLM_FLASH:
        return {
            "reasoning_effort": "low",
            "chat_template_kwargs": {"clear_thinking": True},
        }
    if model == pi.DEFAULT:
        return {"reasoning_budget": 1024}
    return {}


def request_body(model, prompt, limit, params):
    """Use only the same sampling settings allowed by the Pi profile."""
    from lab import engine

    validate(model)
    require(type(limit) is int and 1 <= limit <= 12288, "Invalid output cap")
    effort = (
        params.get("reasoning_effort")
        if isinstance(params, dict) and model in INKLING
        else None
    )
    require(params == sampling(model, effort), "Invalid NVIDIA sampling settings")
    return json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": engine.SHORT_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "max_tokens": limit,
            **params,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def completion(data, model):
    """Convert one non-streaming answer to the direct worker's terminal envelope.

    Discard reasoning and provider metadata. A partial reply can be billed but
    can never become a finding.
    """
    usage = data.get("usage") or {}
    result = {"status": "failed"}
    if usage:
        result["usage"] = {
            "input_tokens": usage["prompt_tokens"],
            "input_tokens_details": usage.get("prompt_tokens_details"),
            "output_tokens": usage["completion_tokens"],
            "output_tokens_details": usage.get("completion_tokens_details"),
            "total_tokens": usage["total_tokens"],
        }
    choices = data.get("choices")
    if data.get("model") != model or not isinstance(choices, list) or len(choices) != 1:
        return result
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        return dict(
            result,
            status="incomplete",
            incomplete_details={"reason": "max_output_tokens"},
        )
    message = choice.get("message") or {}
    if (
        choice.get("finish_reason") != "stop"
        or message.get("role") != "assistant"
        or message.get("refusal")
        or message.get("tool_calls")
        or message.get("function_call")
        or not isinstance(message.get("content"), str)
    ):
        return result
    result.update(
        status="completed",
        output=[
            {
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": message["content"]}],
            }
        ],
    )
    return result
