"""Unified LLM client abstraction supporting Google Gemini and OpenRouter via .env."""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx
from google import genai

from app.config import Settings

logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Common interface for Gemini and OpenRouter text generation clients."""

    @property
    def is_configured(self) -> bool: ...

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    def generate(self, system_prompt: str, user_prompt: str) -> str | None: ...


class GeminiClient:
    """Thin wrapper over google-genai SDK reading model and key from settings."""

    def __init__(self, api_key: str = "", model: str = "") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._client: Any = None
        self._consecutive_failures = 0
        self._tripped = False
        if self._api_key and self._model:
            self._client = genai.Client(api_key=self._api_key)

    @property
    def is_configured(self) -> bool:
        return self._client is not None and bool(self._model) and not self._tripped

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def generate(self, system_prompt: str, user_prompt: str) -> str | None:
        """Invoke Gemini text generation; circuit-breaks after transient 503/429 failures."""
        if not self.is_configured:
            return None
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=f"{system_prompt}\n\n{user_prompt}",
            )
            text = getattr(response, "text", None)
            self._consecutive_failures = 0
            return text.strip() if isinstance(text, str) and text.strip() else None
        except Exception as exc:
            self._consecutive_failures += 1
            msg = str(exc)
            if "503" in msg or "429" in msg or "UNAVAILABLE" in msg or self._consecutive_failures >= 2:
                self._tripped = True
                logger.warning(
                    "Gemini circuit-breaker tripped (%s); remaining steps use fast fallback.",
                    exc,
                )
            else:
                logger.warning("Gemini generation failed (%s); falling back to deterministic builder.", exc)
            return None


class OpenRouterClient:
    """OpenRouter chat completions client configured via OPENROUTER_API_KEY and OPENROUTER_MODEL."""

    def __init__(
        self,
        api_key: str = "",
        model: str = "",
        base_url: str = "https://openrouter.ai/api/v1",
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._model)

    @property
    def provider_name(self) -> str:
        return "openrouter"

    @property
    def model_name(self) -> str:
        return self._model

    def generate(self, system_prompt: str, user_prompt: str) -> str | None:
        """Invoke OpenRouter chat completions; return None if unconfigured or on error."""
        if not self.is_configured:
            return None
        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:5173",
            "X-Title": "JobPilot",
        }
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            choices = data.get("choices") or []
            if not choices:
                return None
            content = choices[0].get("message", {}).get("content", "")
            return content.strip() if isinstance(content, str) and content.strip() else None
        except Exception as exc:
            logger.warning(
                "OpenRouter generation failed (%s); falling back to deterministic builder.",
                exc,
            )
            return None


def build_llm_client(settings: Settings) -> LLMClient:
    """Select Gemini or OpenRouter client strictly from .env Settings."""
    gemini_key = settings.gemini_api_key.get_secret_value().strip()
    gemini_model = settings.gemini_model.strip()
    or_key = settings.openrouter_api_key.get_secret_value().strip()
    or_model = settings.openrouter_model.strip()

    if settings.llm_provider == "openrouter":
        return OpenRouterClient(
            api_key=or_key,
            model=or_model,
            base_url=settings.openrouter_base_url,
        )
    if settings.llm_provider == "gemini":
        return GeminiClient(api_key=gemini_key, model=gemini_model)

    # auto: prefer whichever has both key and model configured
    if gemini_key and gemini_model:
        return GeminiClient(api_key=gemini_key, model=gemini_model)
    if or_key and or_model:
        return OpenRouterClient(
            api_key=or_key,
            model=or_model,
            base_url=settings.openrouter_base_url,
        )
    return GeminiClient(api_key="", model="")
