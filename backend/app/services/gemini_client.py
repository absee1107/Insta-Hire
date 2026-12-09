"""Google Gemini SDK wrapper with deterministic offline fallback."""

from __future__ import annotations

import logging
from typing import Any

from google import genai

logger = logging.getLogger(__name__)


class GeminiClient:
    """Thin wrapper over google-genai SDK reading model and key from settings."""

    def __init__(self, api_key: str = "", model: str = "") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._client: Any = None
        if self._api_key and self._model:
            self._client = genai.Client(api_key=self._api_key)

    @property
    def is_configured(self) -> bool:
        return self._client is not None and bool(self._model)

    def generate(self, system_prompt: str, user_prompt: str) -> str | None:
        """Invoke Gemini text generation; return None if unconfigured or on error."""
        if not self.is_configured:
            return None
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=f"{system_prompt}\n\n{user_prompt}",
            )
            text = getattr(response, "text", None)
            return text.strip() if isinstance(text, str) and text.strip() else None
        except Exception as exc:
            logger.warning("Gemini generation failed (%s); falling back to deterministic builder.", exc)
            return None
