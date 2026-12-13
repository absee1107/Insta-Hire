"""Tests for unified Gemini / OpenRouter LLM client selection and secret masking."""

from __future__ import annotations

import json

import httpx
from pydantic import SecretStr

from app.config import Settings
from app.services.llm_client import GeminiClient, OpenRouterClient, build_llm_client


def test_openrouter_client_calls_chat_completions() -> None:
    """OpenRouterClient sends bearer auth from settings and extracts message content."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Tailored summary from OpenRouter."}}]},
        )

    client = OpenRouterClient(
        api_key="or-test-key",
        model="google/gemini-2.5-flash",
        transport=httpx.MockTransport(handler),
    )
    assert client.is_configured is True
    out = client.generate("System prompt", "User prompt")
    assert out == "Tailored summary from OpenRouter."
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["auth"] == "Bearer or-test-key"


def test_build_llm_client_provider_routing_and_masking() -> None:
    """build_llm_client respects LLM_PROVIDER and masked_summary hides OpenRouter key."""
    s_or = Settings(
        _env_file=None,
        api_key=SecretStr("api-key"),
        llm_provider="openrouter",
        openrouter_api_key=SecretStr("secret-or-token"),
        openrouter_model="openai/gpt-4o-mini",
    )
    client = build_llm_client(s_or)
    assert isinstance(client, OpenRouterClient)
    assert client.is_configured is True
    summary = s_or.masked_summary()
    assert summary["openrouter_api_key_status"] == "configured"
    assert "secret-or-token" not in str(summary)

    s_auto_or = Settings(
        _env_file=None,
        api_key=SecretStr("api-key"),
        llm_provider="auto",
        openrouter_api_key=SecretStr("secret-or-token"),
        openrouter_model="anthropic/claude-3.5-sonnet",
    )
    assert isinstance(build_llm_client(s_auto_or), OpenRouterClient)

    s_gemini = Settings(
        _env_file=None,
        api_key=SecretStr("api-key"),
        llm_provider="gemini",
        gemini_api_key=SecretStr("gem-key"),
        gemini_model="gemini-2.5-flash",
        openrouter_api_key=SecretStr("secret-or-token"),
        openrouter_model="openai/gpt-4o-mini",
    )
    assert isinstance(build_llm_client(s_gemini), GeminiClient)
