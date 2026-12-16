"""Groq-provider met modelontdekking, begrensde herpogingen en daglimietdetectie."""

from __future__ import annotations

import time
from typing import Any

from ..config import ProviderConfig, Settings
from .base import (
    ModelExhausted,
    Provider,
    ProviderError,
    looks_like_daily_limit,
    retry_delay_from_response,
)

API_BASE = "https://api.groq.com/openai/v1"


class GroqProvider(Provider):
    name = "groq"
    key_env = "GROQ_API_KEY"

    def __init__(
        self,
        api_key: str,
        provider: ProviderConfig,
        settings: Settings,
        session: Any | None = None,
        timeout: int = 30,
    ) -> None:
        super().__init__(api_key, provider, settings, session, timeout)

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
                raise ProviderError(f"HTTP {response.status_code}")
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

    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        web_search: bool,
        max_tokens: int,
    ) -> str:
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

        for attempt in range(self.settings.max_retries + 1):
            try:
                response = self.session.post(
                    f"{API_BASE}/chat/completions",
                    headers=self._headers(),
                    json=body,
                    timeout=self.timeout,
                )
            except Exception as exc:
                raise ProviderError(f"Groq {model}: verzoek mislukt ({type(exc).__name__})") from exc

            if response.status_code == 429:
                try:
                    payload = response.json()
                except Exception:
                    payload = {}
                error = payload.get("error") if isinstance(payload, dict) else None
                message = str(error.get("message", "")) if isinstance(error, dict) else ""
                if looks_like_daily_limit(message):
                    self.exhausted.add(model)
                    raise ModelExhausted(f"Groq {model}: daglimiet bereikt")
                if attempt < self.settings.max_retries:
                    delay = retry_delay_from_response(response, message, self.settings, payload)
                    print(f"Waarschuwing: Groq {model}: tijdelijke rate limit; wacht {delay}s")
                    time.sleep(delay)
                    continue
                raise ProviderError(f"Groq {model}: tijdelijke rate limit na {attempt + 1} pogingen")
            if not response.ok:
                raise ProviderError(f"Groq {model}: HTTP {response.status_code}")
            try:
                payload = response.json()
                return str(payload["choices"][0]["message"]["content"] or "")
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise ProviderError(f"Groq {model}: onverwacht antwoordformaat") from exc
        raise ProviderError(f"Groq {model}: geen pogingen uitgevoerd")
