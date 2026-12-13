"""Groq-client met modelontdekking, fallback en geheimbeheer."""

from __future__ import annotations

import os
import re
import time
from typing import Any

import requests

from .config import Config

API_BASE = "https://api.groq.com/openai/v1"


class GroqError(RuntimeError):
    """Fout bij een Groq-aanroep, zonder gevoelige waarden."""


class ModelExhausted(GroqError):
    """Het model heeft zijn daglimiet bereikt."""


class AllModelsUnavailable(GroqError):
    """Geen enkel geconfigureerd model is bruikbaar."""


class GroqClient:
    def __init__(
        self,
        api_key: str,
        config: Config,
        session: Any | None = None,
        timeout: int = 30,
    ) -> None:
        if not api_key:
            raise GroqError("GROQ_API_KEY ontbreekt of is leeg")
        self._api_key = api_key
        self.config = config
        self.session = session or requests.Session()
        self.timeout = timeout
        self.exhausted: set[str] = set()
        self.available: set[str] | None = None

    @classmethod
    def from_environment(cls, config: Config, session: Any | None = None) -> "GroqClient":
        return cls(os.environ.get("GROQ_API_KEY", ""), config, session)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def available_models(self) -> set[str] | None:
        """Vraagt de beschikbare modellen op; bij falen blijven de configmodellen bruikbaar."""
        try:
            response = self.session.get(
                f"{API_BASE}/models", headers=self._headers(), timeout=self.timeout
            )
            if not response.ok:
                raise GroqError(f"HTTP {response.status_code}")
            payload = response.json()
            self.available = {
                str(item["id"])
                for item in payload.get("data", [])
                if isinstance(item, dict) and item.get("id")
            }
        except Exception as exc:
            print(f"Waarschuwing: Groq-modellijst niet opvraagbaar ({exc}); gebruik configuratie")
            self.available = None
        return self.available

    def _models_for(self, kind: str) -> list[str]:
        configured = (
            self.config.search_models if kind == "search" else self.config.text_models
        )
        usable: list[str] = []
        for model in configured:
            if self.available is not None and model not in self.available:
                print(f"Waarschuwing: model {model} is niet beschikbaar en wordt overgeslagen")
                continue
            if model in self.exhausted:
                continue
            usable.append(model)
        return usable

    def _retry_delay(self, response: Any, message: str) -> int:
        """Bepaalt de wachttijd bij een tijdelijke 429, begrensd tot de configuratie."""
        cap = self.config.settings.max_retry_wait_seconds
        if cap <= 0:
            return 0
        raw = ""
        headers = getattr(response, "headers", None) or {}
        if isinstance(headers, dict):
            for key, value in headers.items():
                if key.casefold() == "retry-after":
                    raw = str(value)
                    break
        if not raw:
            match = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", message, re.IGNORECASE)
            if match:
                raw = str(int(match.group(1) or 0) * 60 + float(match.group(2)))
        try:
            seconds = int(float(raw))
        except (TypeError, ValueError):
            seconds = 2
        return max(1, min(seconds, cap))

    def chat(self, model: str, messages: list[dict[str, str]], *, web_search: bool, max_tokens: int) -> str:
        body: dict[str, Any] = {"model": model, "messages": messages}
        if web_search:
            body["tools"] = [{"type": "browser_search"}]
            body["tool_choice"] = "required"
        if model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"
            body["max_completion_tokens"] = max_tokens
        elif "qwen" in model:
            body["reasoning_format"] = "hidden"
            body["max_completion_tokens"] = max_tokens
        else:
            body["max_completion_tokens"] = max_tokens

        for attempt in range(self.config.settings.max_retries + 1):
            response = self.session.post(
                f"{API_BASE}/chat/completions",
                headers=self._headers(),
                json=body,
                timeout=self.timeout,
            )
            if response.status_code == 429:
                message = str(response.json().get("error", {}).get("message", ""))
                if "daily" in message.casefold() or "per day" in message.casefold():
                    self.exhausted.add(model)
                    raise ModelExhausted(f"{model}: daglimiet bereikt")
                if attempt < self.config.settings.max_retries:
                    delay = self._retry_delay(response, message)
                    print(f"Waarschuwing: {model}: tijdelijke rate limit; wacht {delay}s")
                    time.sleep(delay)
                    continue
                raise GroqError(f"{model}: tijdelijke rate limit na {attempt + 1} pogingen")
            if not response.ok:
                raise GroqError(f"{model}: HTTP {response.status_code}")
            payload = response.json()
            try:
                return str(payload["choices"][0]["message"]["content"] or "")
            except (KeyError, IndexError, TypeError) as exc:
                raise GroqError(f"{model}: onverwacht antwoordformaat") from exc
        raise GroqError(f"{model}: geen pogingen uitgevoerd")

    def chat_with_fallback(
        self,
        messages: list[dict[str, str]],
        *,
        kind: str = "text",
        web_search: bool = False,
        max_tokens: int = 3000,
    ) -> tuple[str, str]:
        """Probeert modellen in volgorde tot er één antwoordt."""
        last_error: GroqError | None = None
        for model in self._models_for(kind):
            try:
                return self.chat(model, messages, web_search=web_search, max_tokens=max_tokens), model
            except GroqError as exc:
                last_error = exc
                print(f"Waarschuwing: {exc}")
        raise AllModelsUnavailable(f"Geen model beschikbaar voor {kind}: {last_error or 'geen modellen'}")
