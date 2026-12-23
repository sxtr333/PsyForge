"""Strict OpenAI-style response parsing."""
from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from pfkit.contracts import Decision

PERMANENT_HTTP = frozenset({401, 403})
TRANSIENT_HTTP = frozenset(range(500, 600))


def unwrap_json_text(content: str) -> str:
    """Strip fences and pick the first balanced `{...}` object."""
    text = content.strip()
    if not text:
        return ""
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
            text = "\n".join(lines[1:-1]).strip()
    start = text.find("{")
    if start < 0:
        return text
    depth = 0
    in_str = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return text[start:]


def extract_usage(body: dict[str, Any]) -> tuple[int | None, int | None]:
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return None, None
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    input_tokens = prompt if isinstance(prompt, int) and prompt >= 0 else None
    output_tokens = completion if isinstance(completion, int) and completion >= 0 else None
    return input_tokens, output_tokens


def message_content(body: dict[str, Any]) -> str | None:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    first = choices[0]
    if not isinstance(first, dict):
        return None
    message = first.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if content is None:
        return None
    if not isinstance(content, str):
        return None
    return content


def parse_decision_json(content: str | None) -> Decision:
    if content is None:
        raise ValueError("invalid_json")
    stripped = unwrap_json_text(content)
    if not stripped:
        raise ValueError("invalid_json")
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        raise ValueError("invalid_json") from None
    if not isinstance(data, dict):
        raise ValueError("invalid_json")
    try:
        return Decision.model_validate(data)
    except ValidationError:
        raise ValueError("invalid_decision") from None