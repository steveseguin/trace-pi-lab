"""Shared wire format for one non-streaming Chat Completions review."""

import json

from lab import engine
from lab.v2.index import require


def encode(model, prompt, limit, params):
    require(type(limit) is int and 1 <= limit <= 12288, "Invalid output cap")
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
    if data.get("model") != model:
        return dict(result, status="model_mismatch")
    if not isinstance(choices, list) or len(choices) != 1:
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
