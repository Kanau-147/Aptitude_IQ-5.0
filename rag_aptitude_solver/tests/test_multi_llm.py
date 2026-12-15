"""Offline unit tests for multi-LLM free provider routing, auto-failover, and switch-and-continue recovery."""
from __future__ import annotations

import io
import json
import os
import unittest
import urllib.error
from types import SimpleNamespace
from unittest.mock import patch

import tests.mocks  # noqa: F401
from core import clients, config
from core.logging_utils import redact_secrets
from core.retrieval import RetrievedChunk
from core.solver import SolveResult, answer


class _FakeHTTPResp:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _RateLimitErr(RuntimeError):
    status_code = 429


class TestMultiLLM(unittest.TestCase):
    def setUp(self):
        clients.clear_provider_cooldown()

    def tearDown(self):
        clients.clear_provider_cooldown()

    def test_provider_catalog_and_secret_redaction(self):
        self.assertEqual(
            config.SUPPORTED_LLM_PROVIDERS,
            ("groq", "gemini", "openrouter", "mistral"),
        )
        for pid in config.SUPPORTED_LLM_PROVIDERS:
            self.assertIn(pid, config.PROVIDER_CATALOG)
            self.assertTrue(config.PROVIDER_CATALOG[pid]["models"])

        noisy = (
            "GEMINI_API_KEY=AIzaSyDummySecretValue1234567890abcdef "
            "OPENROUTER_API_KEY=sk-or-v1-dummy1234567890abcdef12 "
            "GROQ_API_KEY=gsk_dummygroqsecret1234567890ab"
        )
        scrubbed = redact_secrets(noisy)
        self.assertNotIn("AIzaSyDummy", scrubbed)
        self.assertNotIn("sk-or-v1-dummy", scrubbed)
        self.assertNotIn("gsk_dummygroqsecret", scrubbed)

    def test_auto_failover_from_rate_limited_groq_to_gemini_and_cooldown(self):
        env_patch = {
            "LLM_PROVIDER": "groq",
            "LLM_FAILOVER_ORDER": "groq,gemini,openrouter,mistral",
            "AUTO_LLM_FAILOVER": "true",
            "LLM_MAX_RETRIES": "0",
            "GROQ_API_KEY": "gsk_fake_groq_key_1234567890123456",
            "GEMINI_API_KEY": "AIzaFakeGeminiTestKey123456789012345",
        }

        class _FailingGroq:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        raise _RateLimitErr("HTTP 429 tokens per day rate limit exceeded")

        def _fake_urlopen(req, timeout=45.0):
            self.assertIn("generativelanguage.googleapis.com", req.full_url)
            return _FakeHTTPResp(
                {
                    "choices": [
                        {"message": {"content": "Solved via Google Gemini free tier.", "tool_calls": []}}
                    ]
                }
            )

        with patch.dict(os.environ, env_patch, clear=False), patch.object(
            clients, "get_groq_client", return_value=_FailingGroq()
        ), patch("urllib.request.urlopen", side_effect=_fake_urlopen):
            resp = clients.chat_completion_with_fallback(
                messages=[{"role": "user", "content": "Hello"}],
                temperature=0.0,
            )

        self.assertEqual(resp.provider_used, "gemini")
        self.assertTrue(resp.provider_switched)
        self.assertTrue(resp.fallback_triggered)
        self.assertIn("Solved via Google Gemini", resp.message.content)

        with patch.dict(os.environ, env_patch, clear=False):
            statuses = {p["id"]: p for p in clients.get_llm_providers_status()}
        self.assertEqual(statuses["groq"]["status"], "rate_limited")
        self.assertGreater(statuses["groq"]["cooldown_remaining_s"], 0)
        self.assertEqual(statuses["gemini"]["status"], "ready")

    def test_openai_compat_tool_calling_and_400_tool_retry(self):
        env_patch = {
            "LLM_PROVIDER": "openrouter",
            "AUTO_LLM_FAILOVER": "false",
            "LLM_MAX_RETRIES": "0",
            "OPENROUTER_API_KEY": "sk-or-v1-fakeopenrouter1234567890abcdef",
            "OPENROUTER_MODEL": "meta-llama/llama-3.3-70b-instruct:free",
        }
        calls = {"count": 0}

        def _retry_no_tools(req, timeout=45.0):
            calls["count"] += 1
            body = json.loads(req.data.decode("utf-8"))
            if calls["count"] == 1:
                self.assertIn("tools", body)
                raise urllib.error.HTTPError(
                    req.full_url,
                    400,
                    "Bad Request",
                    {},
                    io.BytesIO(b'{"error": {"message": "Tool calling schema unsupported for this free model"}}'),
                )
            self.assertNotIn("tools", body)
            return _FakeHTTPResp({"choices": [{"message": {"content": "Fallback without tools OK"}}]})

        with patch.dict(os.environ, env_patch, clear=False), patch(
            "urllib.request.urlopen", side_effect=_retry_no_tools
        ):
            resp = clients.chat_completion_with_fallback(
                messages=[{"role": "user", "content": "2+2"}],
                tools=[{"type": "function", "function": {"name": "calculate", "parameters": {}}}],
            )
        self.assertEqual(calls["count"], 2)
        self.assertEqual(resp.provider_used, "openrouter")
        self.assertEqual(resp.message.content, "Fallback without tools OK")

        # Now test tool calling + answer() loop with OpenAI-compatible payload
        tool_calls_seq = {"step": 0}

        def _tool_sequence(req, timeout=45.0):
            tool_calls_seq["step"] += 1
            if tool_calls_seq["step"] == 1:
                return _FakeHTTPResp(
                    {
                        "choices": [
                            {
                                "message": {
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {
                                                "name": "calculate",
                                                "arguments": json.dumps({"expression": "15 * 10 / (15 + 10)"}),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                )
            return _FakeHTTPResp(
                {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "### Concept Used\nCombined work rate [1].\n"
                                    "### Step-by-Step Solution\n(15 * 10)/(15 + 10) = 6 days.\n"
                                    "### Calculator Verification\n15 * 10 / (15 + 10) = 6\n"
                                    "### Final Answer\n6 days"
                                )
                            }
                        }
                    ]
                }
            )

        prep = SolveResult(
            status="ok",
            question="A in 15 days, B in 10 days. Together?",
            detected_topic="Time & Work",
            detected_subject="Quantitative Aptitude",
            confidence="high",
            sources=[
                type(
                    "Src",
                    (),
                    {
                        "topic": "Time & Work",
                        "section": "Rates",
                        "source": "time_work.md",
                        "score": 0.9,
                        "hybrid_score": 0.9,
                        "text": "Combined time = (a*b)/(a+b).",
                        "record_type": "curated_note",
                        "verified": True,
                    },
                )()
            ],
        )

        with patch.dict(os.environ, env_patch, clear=False), patch(
            "urllib.request.urlopen", side_effect=_tool_sequence
        ):
            out = answer(prep, preferred_provider="openrouter", allow_provider_failover=False)

        self.assertEqual(out.status, "ok")
        self.assertEqual(out.provider, "openrouter")
        self.assertEqual(out.final_answer, "6 days")
        self.assertTrue(out.calculations)

    def test_no_failover_rate_limit_preserves_recovery_and_switch_continues(self):
        env_patch = {
            "LLM_PROVIDER": "groq",
            "AUTO_LLM_FAILOVER": "false",
            "LLM_MAX_RETRIES": "0",
            "GROQ_API_KEY": "gsk_fake_groq_key_1234567890123456",
            "GEMINI_API_KEY": "AIzaFakeGeminiTestKey123456789012345",
        }

        class _RateLimitedGroq:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        raise _RateLimitErr("Rate limit exceeded (429)")

        prep = SolveResult(
            status="ok",
            question="240 m train in 12 s. Speed in km/h?",
            detected_topic="Trains & Speed",
            detected_subject="Quantitative Aptitude",
            confidence="high",
            sources=[],
        )

        with patch.dict(os.environ, env_patch, clear=False), patch.object(
            clients, "get_groq_client", return_value=_RateLimitedGroq()
        ):
            limited_res = answer(prep, preferred_provider="groq", allow_provider_failover=False)

        self.assertEqual(limited_res.status, "error")
        self.assertTrue(limited_res.rate_limited)
        self.assertEqual(limited_res.failed_provider, "groq")

        # User switches provider in-app and immediately continues the same question
        def _gemini_ok(req, timeout=45.0):
            return _FakeHTTPResp(
                {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "### Concept Used\nSpeed = Distance / Time.\n"
                                    "### Step-by-Step Solution\n240 / 12 = 20 m/s = 72 km/h.\n"
                                    "### Calculator Verification\n20 * 18 / 5 = 72\n"
                                    "### Final Answer\n72 km/h"
                                )
                            }
                        }
                    ]
                }
            )

        with patch.dict(os.environ, env_patch, clear=False), patch(
            "urllib.request.urlopen", side_effect=_gemini_ok
        ):
            clients.set_active_llm_provider("gemini", model="gemini-2.5-flash")
            continued_res = answer(prep)

        self.assertEqual(continued_res.status, "ok")
        self.assertEqual(continued_res.provider, "gemini")
        self.assertEqual(continued_res.final_answer, "72 km/h")


if __name__ == "__main__":
    unittest.main()
