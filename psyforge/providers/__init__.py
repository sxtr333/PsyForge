"""HTTP adapters for Ollama and DeepSeek."""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from pfkit.contracts import Decision, Failure, Prompt, Reply, Route

from ._http import make_async_client, set_test_transport
from ._parse import (
    TRANSIENT_HTTP,
    extract_usage,
    message_content,
    parse_decision_json,
    unwrap_json_text,
)
from ._payload import (
    build_deepseek_payload,
    build_ollama_payload,
    endpoint_and_headers,
    schema_retry_prompt,
)

__all__ = [
    "request",
    "request_spatial_turn",
    "set_test_transport",
    "probe_ollama_model",
    "unwrap_json_text",
]

OLLAMA_URL = "http://127.0.0.1:11434/v1/chat/completions"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"

_PERMANENT = frozenset({"config", "auth", "model_missing", "cloud_denied", "budget"})


def _pf3_drive_reserve(n: int = 1) -> None:
    root = Path(__file__).resolve().parents[2]
    script = root / "PF3" / "drive.py"
    if not script.is_file():
        return
    proc = subprocess.run(
        [sys.executable, str(script), "reserve", str(n)],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise Failure("budget", 0)


def _sleep_seconds(response: httpx.Response | None) -> float:
    if response is None:
        return 0.5
    raw = response.headers.get("Retry-After")
    if raw is None:
        return 1.0
    try:
        return min(max(float(raw), 0.0), 30.0)
    except ValueError:
        return 1.0


def _status_code(body: dict[str, Any] | None, status: int) -> str:
    if status in (401, 403):
        return "auth"
    if status == 404:
        return "model_missing"
    if status == 429:
        return "rate_limit"
    if status in TRANSIENT_HTTP:
        return "unavailable"
    if status in (301, 302, 303, 307, 308):
        return "config"
    if body and isinstance(body.get("error"), dict):
        err_type = body["error"].get("type")
        if err_type == "authentication_error":
            return "auth"
        if err_type == "invalid_request_error" and status == 404:
            return "model_missing"
    return "config"


def _build_payload(route: Route, prompt: Prompt) -> dict:
    if route.backend == "ollama":
        return build_ollama_payload(route, prompt)
    if route.backend == "deepseek":
        return build_deepseek_payload(route, prompt)
    raise Failure("config", 0)


async def _post_once(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    payload: dict,
) -> tuple[httpx.Response | None, dict[str, Any] | None, str | None]:
    try:
        response = await client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException:
        return None, None, "timeout"
    except httpx.RequestError:
        return None, None, "unavailable"

    if response.is_redirect:
        return response, None, "config"

    body: dict[str, Any] | None
    try:
        parsed = response.json()
        body = parsed if isinstance(parsed, dict) else None
    except ValueError:
        body = None

    if response.status_code == 200:
        return response, body, None

    return response, body, _status_code(body, response.status_code)


async def request(
    route: Route,
    prompt: Prompt,
    *,
    allow_cloud: bool,
    max_attempts: int,
) -> Reply:
    started = time.monotonic()
    if max_attempts <= 0:
        raise Failure("budget", 0)
    if route.backend == "mock":
        raise Failure("config", 0)
    if route.backend not in ("ollama", "deepseek"):
        raise Failure("config", 0)

    api_key: str | None = None
    if route.backend == "deepseek":
        if not allow_cloud:
            raise Failure("cloud_denied", 0)
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            raise Failure("auth", 0)

    url, headers = endpoint_and_headers(route.backend, api_key=api_key)
    attempts_done = 0
    last_transient = "unavailable"
    working_prompt = prompt
    input_tokens: int | None = None
    output_tokens: int | None = None

    async with make_async_client(timeout=route.timeout_s) as client:
        for attempt in range(max_attempts):
            attempts_done += 1
            if route.backend == "ollama":
                _pf3_drive_reserve(1)
            payload = _build_payload(route, working_prompt)
            response, body, fail_code = await _post_once(client, url, headers, payload)

            if fail_code is not None:
                if fail_code in _PERMANENT:
                    raise Failure(fail_code, attempts_done)
                last_transient = fail_code
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(_sleep_seconds(response))
                    continue
                raise Failure(last_transient, attempts_done)

            assert body is not None
            input_tokens, output_tokens = extract_usage(body)
            content = message_content(body)
            try:
                decision = parse_decision_json(content)
            except ValueError as exc:
                last_transient = str(exc)
                if attempt + 1 < max_attempts:
                    working_prompt = schema_retry_prompt(prompt)
                    await asyncio.sleep(0.0)
                    continue
                raise Failure(last_transient, attempts_done) from None

            elapsed_ms = int((time.monotonic() - started) * 1000)
            return Reply(
                decision=decision,
                attempts=attempts_done,
                elapsed_ms=elapsed_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

    raise Failure(last_transient, attempts_done)


async def request_spatial_turn(
    route: Route,
    prompt: Prompt,
    *,
    allow_cloud: bool,
    max_attempts: int,
    parse_turn,
    retry_suffix: str,
):
    """Like request(), but parses a combined spatial JSON turn via parse_turn(content)."""
    from psyforge.spatial.models import SpatialTurn

    started = time.monotonic()
    if max_attempts <= 0:
        raise Failure("budget", 0)
    if route.backend == "mock":
        raise Failure("config", 0)
    if route.backend not in ("ollama", "deepseek"):
        raise Failure("config", 0)

    api_key: str | None = None
    if route.backend == "deepseek":
        if not allow_cloud:
            raise Failure("cloud_denied", 0)
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            raise Failure("auth", 0)

    url, headers = endpoint_and_headers(route.backend, api_key=api_key)
    attempts_done = 0
    last_transient = "invalid_spatial_turn"
    working_prompt = prompt
    input_tokens: int | None = None
    output_tokens: int | None = None

    async with make_async_client(timeout=route.timeout_s) as client:
        for attempt in range(max_attempts):
            attempts_done += 1
            if route.backend == "ollama":
                _pf3_drive_reserve(1)
            payload = _build_payload(route, working_prompt)
            response, body, fail_code = await _post_once(client, url, headers, payload)

            if fail_code is not None:
                if fail_code in _PERMANENT:
                    raise Failure(fail_code, attempts_done)
                last_transient = fail_code
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(_sleep_seconds(response))
                    continue
                raise Failure(last_transient, attempts_done)

            assert body is not None
            input_tokens, output_tokens = extract_usage(body)
            content = message_content(body)
            try:
                turn: SpatialTurn = parse_turn(content)
            except ValueError as exc:
                last_transient = str(exc) if str(exc) else "invalid_spatial_turn"
                if attempt + 1 < max_attempts:
                    working_prompt = Prompt(
                        system=prompt.system,
                        user=prompt.user + "\n\n" + retry_suffix,
                    )
                    await asyncio.sleep(0.0)
                    continue
                raise Failure(last_transient, attempts_done) from None

            elapsed_ms = int((time.monotonic() - started) * 1000)
            reply = Reply(
                decision=turn.decision,
                attempts=attempts_done,
                elapsed_ms=elapsed_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            return turn, reply

    raise Failure(last_transient, attempts_done)


async def probe_ollama_model(model: str) -> bool:
    """Loopback model list for coordinator preflight; skipped under test transport."""
    from ._http import _test_transport

    if _test_transport is not None:
        return True
    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
            response = await client.get("http://127.0.0.1:11434/api/tags")
        if response.status_code != 200:
            return False
        data = response.json()
        models = data.get("models", [])
        if not isinstance(models, list):
            return False
        names = {str(m.get("name", "")) for m in models if isinstance(m, dict)}
        prefix = model.split(":", 1)[0]
        return model in names or any(n.startswith(prefix) for n in names)
    except httpx.HTTPError:
        return False