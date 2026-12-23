"""Provider HTTP adapters — httpx.MockTransport only, no live network."""
from __future__ import annotations

import asyncio
import json
import os
import unittest
from unittest import mock

import httpx

from pfkit.contracts import Failure, Prompt, Reply, Route
from psyforge.providers import request, set_test_transport

_VALID = json.dumps(
    {
        "action": "say",
        "slot": None,
        "line": "Привет.",
        "mood": "спокойствие",
        "dx": 0.0,
        "dz": 0.0,
        "yaw": 0.0,
    },
    ensure_ascii=False,
)

_PROMPT = Prompt(system="Ты фигура.", user="Сделай ход.")
_OLLAMA = Route(backend="ollama", model="qwen2.5:7b-instruct", timeout_s=5.0, max_tokens=128)
_DEEPSEEK = Route(backend="deepseek", model="deepseek-chat", timeout_s=5.0, max_tokens=128)
_FAKE_KEY = "sk-fake-deepseek-test-secret-abcdef"


def _openai_body(content: str, *, usage: dict | None = None) -> dict:
    return {
        "choices": [{"message": {"content": content, "reasoning_content": "hidden"}}],
        "usage": usage or {"prompt_tokens": 11, "completion_tokens": 22},
    }


def _transport(handler) -> httpx.MockTransport:
    def sync_handler(request: httpx.Request) -> httpx.Response:
        return handler(request)

    return httpx.MockTransport(sync_handler)


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        # Every request in this suite uses MockTransport. It must not depend
        # on or consume the operator's production PF3 generation ledger.
        patcher = mock.patch("psyforge.providers._pf3_drive_reserve")
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        set_test_transport(None)

    async def _run(
        self,
        route: Route,
        handler,
        *,
        allow_cloud: bool = True,
        max_attempts: int = 2,
        env_key: str | None = _FAKE_KEY,
    ) -> Reply:
        set_test_transport(_transport(handler))
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": env_key or ""}, clear=False):
            if env_key is None:
                os.environ.pop("DEEPSEEK_API_KEY", None)
            return await request(
                route, _PROMPT, allow_cloud=allow_cloud, max_attempts=max_attempts
            )

    async def test_success_ollama(self) -> None:
        seen_urls: list[str] = []

        def handler(req: httpx.Request) -> httpx.Response:
            seen_urls.append(str(req.url))
            self.assertNotIn("Authorization", req.headers)
            body = json.loads(req.content.decode())
            self.assertEqual(body["model"], "qwen2.5:7b-instruct")
            self.assertEqual(body["response_format"], {"type": "json_object"})
            return httpx.Response(200, json=_openai_body(_VALID))

        reply = await self._run(_OLLAMA, handler, allow_cloud=False)
        self.assertEqual(reply.decision.line, "Привет.")
        self.assertEqual(reply.attempts, 1)
        self.assertEqual(reply.input_tokens, 11)
        self.assertEqual(reply.output_tokens, 22)
        self.assertTrue(seen_urls[0].startswith("http://127.0.0.1:11434/"))

    async def test_success_deepseek(self) -> None:
        seen_urls: list[str] = []

        def handler(req: httpx.Request) -> httpx.Response:
            seen_urls.append(str(req.url))
            auth = req.headers.get("Authorization", "")
            self.assertTrue(auth.startswith("Bearer "))
            self.assertIn(_FAKE_KEY, auth)
            body = json.loads(req.content.decode())
            self.assertEqual(body["response_format"], {"type": "json_object"})
            return httpx.Response(200, json=_openai_body(_VALID))

        reply = await self._run(_DEEPSEEK, handler)
        self.assertEqual(reply.decision.action, "say")
        self.assertEqual(seen_urls[0], "https://api.deepseek.com/chat/completions")

    async def test_whitespace_only_content(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(200, json=_openai_body("   \n  "))

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertEqual(ctx.exception.code, "invalid_json")
        self.assertEqual(ctx.exception.attempts, 1)
        self.assertEqual(calls["n"], 1)

    async def test_extra_field_rejected(self) -> None:
        bad = json.dumps(
            {
                "action": "pass",
                "slot": None,
                "line": "Ок.",
                "mood": "ожидание",
                "dx": 0.0,
                "dz": 0.0,
                "yaw": 0.0,
                "extra": True,
            },
            ensure_ascii=False,
        )
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(200, json=_openai_body(bad))

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertEqual(ctx.exception.code, "invalid_decision")
        self.assertEqual(calls["n"], 1)

    async def test_invalid_enum(self) -> None:
        bad = json.dumps(
            {
                "action": "fly",
                "slot": None,
                "line": "Ок.",
                "mood": "ожидание",
                "dx": 0.0,
                "dz": 0.0,
                "yaw": 0.0,
            },
            ensure_ascii=False,
        )

        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=_openai_body(bad))

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertEqual(ctx.exception.code, "invalid_decision")

    async def test_truncated_json_retries_then_fails(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(200, json=_openai_body('{"action": "say",'))

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=2)
        self.assertEqual(ctx.exception.code, "invalid_json")
        self.assertEqual(ctx.exception.attempts, 2)
        self.assertEqual(calls["n"], 2)

    async def test_unsupported_model(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                404,
                json={"error": {"message": "model not found", "type": "invalid_request_error"}},
            )

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=2)
        self.assertEqual(ctx.exception.code, "model_missing")
        self.assertEqual(ctx.exception.attempts, 1)

    async def test_unavailable_server(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(503, json={"error": {"message": "down"}})

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=2)
        self.assertEqual(ctx.exception.code, "unavailable")
        self.assertEqual(ctx.exception.attempts, 2)
        self.assertEqual(calls["n"], 2)

    async def test_rate_limit_retry(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "rate"})
            return httpx.Response(200, json=_openai_body(_VALID))

        reply = await self._run(_OLLAMA, handler, max_attempts=2)
        self.assertEqual(reply.attempts, 2)
        self.assertEqual(calls["n"], 2)

    async def test_auth_401(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"error": {"message": "bad key"}})

        with self.assertRaises(Failure) as ctx:
            await self._run(_DEEPSEEK, handler, max_attempts=2)
        self.assertEqual(ctx.exception.code, "auth")
        self.assertEqual(ctx.exception.attempts, 1)

    async def test_timeout(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            raise httpx.ReadTimeout("slow", request=httpx.Request("POST", "http://test"))

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=2)
        self.assertEqual(ctx.exception.code, "timeout")
        self.assertEqual(ctx.exception.attempts, 2)

    async def test_max_attempts_one_no_retry(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(503, json={})

        with self.assertRaises(Failure):
            await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertEqual(calls["n"], 1)

    async def test_max_attempts_zero_blocks_network(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(200, json=_openai_body(_VALID))

        with self.assertRaises(Failure) as ctx:
            set_test_transport(_transport(handler))
            await request(_OLLAMA, _PROMPT, allow_cloud=False, max_attempts=0)
        self.assertEqual(ctx.exception.code, "budget")
        self.assertEqual(ctx.exception.attempts, 0)
        self.assertEqual(calls["n"], 0)

    async def test_failure_never_leaks_secret(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                401,
                json={"error": {"message": f"invalid key {_FAKE_KEY}"}},
            )

        with self.assertRaises(Failure) as ctx:
            await self._run(_DEEPSEEK, handler, max_attempts=1)
        self.assertEqual(str(ctx.exception), "auth")
        self.assertNotIn(_FAKE_KEY, repr(ctx.exception))

    async def test_redirect_forbidden(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": "https://evil.example/"})

        with self.assertRaises(Failure) as ctx:
            await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertEqual(ctx.exception.code, "config")

    async def test_cloud_denied_without_flag(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(200, json=_openai_body(_VALID))

        with self.assertRaises(Failure) as ctx:
            await self._run(_DEEPSEEK, handler, allow_cloud=False)
        self.assertEqual(ctx.exception.code, "cloud_denied")
        self.assertEqual(ctx.exception.attempts, 0)
        self.assertEqual(calls["n"], 0)

    async def test_cloud_without_key(self) -> None:
        calls = {"n": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(200, json=_openai_body(_VALID))

        with self.assertRaises(Failure) as ctx:
            await self._run(_DEEPSEEK, handler, env_key=None)
        self.assertEqual(ctx.exception.code, "auth")
        self.assertEqual(ctx.exception.attempts, 0)
        self.assertEqual(calls["n"], 0)

    async def test_mock_backend_is_config(self) -> None:
        route = Route(backend="mock", model="ignored")
        with self.assertRaises(Failure) as ctx:
            await request(route, _PROMPT, allow_cloud=False, max_attempts=1)
        self.assertEqual(ctx.exception.code, "config")
        self.assertEqual(ctx.exception.attempts, 0)

    async def test_cancel_propagates(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(503, json={})

        set_test_transport(_transport(handler))
        task = asyncio.create_task(
            request(_OLLAMA, _PROMPT, allow_cloud=False, max_attempts=2)
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_unknown_usage_tokens_null(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=_openai_body(_VALID, usage={"prompt_tokens": "x"}))

        reply = await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertIsNone(reply.input_tokens)
        self.assertIsNone(reply.output_tokens)

    async def test_line_with_internal_whitespace_ok(self) -> None:
        inner = json.dumps(
            {
                "action": "say",
                "slot": None,
                "line": "  Привет  ",
                "mood": "спокойствие",
                "dx": 0.0,
                "dz": 0.0,
                "yaw": 0.0,
            },
            ensure_ascii=False,
        )

        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=_openai_body(inner))

        reply = await self._run(_OLLAMA, handler, max_attempts=1)
        self.assertEqual(reply.decision.line, "Привет")


if __name__ == "__main__":
    unittest.main()