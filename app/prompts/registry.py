"""Prompt registry: LangSmith source-of-truth + committed fallbacks + manual reload.

Behaviour:
- ``load()``  installs committed fallbacks immediately, then (if enabled) tries to pull
  the latest versions from LangSmith. Failures are non-fatal — the fallback stays.
- ``reload()`` re-pulls the latest versions on demand; wired to POST /admin/prompts/reload.
- Prompts are cached in memory and NOT re-fetched per request (fast, offline-tolerant hot path).
"""
from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.prompts import fallback

logger = logging.getLogger(__name__)


class PromptRegistry:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._cache: dict[str, Any] = {}
        self._source: dict[str, str] = {}

    def load(self) -> dict:
        for key, spec in fallback.PROMPTS.items():
            self._cache[key] = spec["template"]
            self._source[key] = "fallback"
        if self._settings.langsmith_prompts_enabled:
            return self._pull_all()
        return {"enabled": False, "prompts": self.info()}

    def reload(self) -> dict:
        """Manually re-pull the latest prompt versions from LangSmith."""
        if not self._settings.langsmith_prompts_enabled:
            return {
                "enabled": False,
                "message": "LANGSMITH_PROMPTS_ENABLED is false; serving committed fallbacks.",
                "prompts": self.info(),
            }
        return self._pull_all()

    def _pull_all(self) -> dict:
        try:
            from langsmith import Client
        except Exception as exc:  # pragma: no cover - import guard
            logger.warning("langsmith client unavailable: %s", exc)
            return {"enabled": True, "pulled": [], "failed": [{"error": str(exc)}],
                    "prompts": self.info()}

        client = Client(api_key=self._settings.langsmith_api_key, api_url=self._settings.langsmith_api_url)
        pulled: list[str] = []
        failed: list[dict] = []
        for key, spec in fallback.PROMPTS.items():
            identifier = spec["langsmith"]
            try:
                self._cache[key] = client.pull_prompt(identifier)
                self._source[key] = "langsmith"
                pulled.append(key)
            except Exception as exc:
                failed.append({"key": key, "identifier": identifier, "error": str(exc)})
                logger.warning("prompt pull failed for %s (%s): %s", key, identifier, exc)
        return {"enabled": True, "pulled": pulled, "failed": failed, "prompts": self.info()}

    def get(self, key: str):
        try:
            return self._cache[key]
        except KeyError as exc:
            raise KeyError(f"Unknown prompt {key!r}; known: {list(self._cache)}") from exc

    def info(self) -> dict:
        """Report each prompt's current source ('langsmith' or 'fallback')."""
        return {key: self._source.get(key, "unloaded") for key in fallback.PROMPTS}
