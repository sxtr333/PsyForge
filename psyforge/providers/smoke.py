"""One-shot Ollama JSON smoke test; records budget in .pf2-local when asked."""
from __future__ import annotations

import asyncio
import json

from pfkit.contracts import Failure, Prompt, Route

from . import request
from .local_journal import LOCAL_CAP, add_local_requests, read_local_requests


async def smoke_ollama_decision(
    model: str = "qwen2.5:7b-instruct",
    *,
    record: bool = True,
) -> dict:
    """Single chat/completions JSON Decision; raises Failure if server down."""
    if record and read_local_requests() >= LOCAL_CAP:
        raise Failure("budget", 0)
    route = Route(backend="ollama", model=model, timeout_s=120.0, max_tokens=96)
    prompt = Prompt(
        system="Отвечай только одним JSON Decision без пояснений.",
        user=(
            'Верни JSON: {"action":"pass","slot":null,"line":"Ок.","mood":"ожидание",'
            '"dx":0.0,"dz":0.0,"yaw":0.0}'
        ),
    )
    reply = await request(route, prompt, allow_cloud=False, max_attempts=1)
    out = {
        "model": model,
        "action": reply.decision.action,
        "attempts": reply.attempts,
        "elapsed_ms": reply.elapsed_ms,
    }
    if record:
        add_local_requests(reply.attempts)
    return out


def main() -> int:
    try:
        result = asyncio.run(smoke_ollama_decision())
    except Failure as exc:
        print(json.dumps({"ok": False, "code": exc.code, "attempts": exc.attempts}))
        return 1
    print(json.dumps({"ok": True, **result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())