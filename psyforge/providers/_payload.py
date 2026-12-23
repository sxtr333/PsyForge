"""Provider-specific request bodies."""
from __future__ import annotations

from pfkit.contracts import Prompt, Route

_SCHEMA_HINT = (
    "Верни один JSON-объект Decision с полями action, slot, line, mood, dx, dz, yaw "
    "без других ключей."
)


def schema_retry_prompt(prompt: Prompt) -> Prompt:
    return Prompt(system=prompt.system, user=f"{prompt.user}\n\n{_SCHEMA_HINT}")


def build_ollama_payload(route: Route, prompt: Prompt) -> dict:
    return {
        "model": route.model,
        "messages": [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": prompt.user},
        ],
        "max_tokens": route.max_tokens,
        "stream": False,
        "response_format": {"type": "json_object"},
    }


def build_deepseek_payload(route: Route, prompt: Prompt) -> dict:
    return {
        "model": route.model,
        "messages": [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": prompt.user},
        ],
        "max_tokens": route.max_tokens,
        "stream": False,
        "response_format": {"type": "json_object"},
    }


def endpoint_and_headers(backend: str, *, api_key: str | None) -> tuple[str, dict[str, str]]:
    if backend == "ollama":
        return "http://127.0.0.1:11434/v1/chat/completions", {"Content-Type": "application/json"}
    if backend == "deepseek":
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return "https://api.deepseek.com/chat/completions", headers
    raise ValueError(backend)