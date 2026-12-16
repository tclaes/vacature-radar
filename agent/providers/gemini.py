"""Google Gemini-provider via de Generative Language API."""

from __future__ import annotations

import json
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

API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(Provider):
    name = "gemini"
    key_env = "GEMINI_API_KEY"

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
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }

    def available_models(self) -> set[str] | None:
        """Haalt alle beschikbare generateContent-modellen op, met paginering."""
        try:
            found: set[str] = set()
            token: str | None = None
            for _ in range(50):
                params: dict[str, Any] = {"pageSize": 1000}
                if token:
                    params["pageToken"] = token
                response = self.session.get(
                    f"{API_BASE}/models",
                    headers=self._headers(),
                    params=params,
                    timeout=self.timeout,
                )
                if not response.ok:
                    raise ProviderError(f"HTTP {response.status_code}")
                payload = response.json()
                for item in payload.get("models", []) or []:
                    if not isinstance(item, dict) or not item.get("name"):
                        continue
                    methods = item.get("supportedGenerationMethods")
                    if isinstance(methods, list) and "generateContent" not in methods:
                        continue
                    name = str(item["name"])
                    if name.startswith("models/"):
                        name = name[len("models/") :]
                    found.add(name)
                token = payload.get("nextPageToken")
                if not token:
                    break
            self.available = found
        except Exception as exc:
            print(f"Waarschuwing: Gemini-modellijst niet opvraagbaar ({exc}); gebruik configuratie")
            self.available = None
        return self.available

    @staticmethod
    def _build_body(
        messages: list[dict[str, str]], *, web_search: bool, max_tokens: int
    ) -> dict[str, Any]:
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        for message in messages:
            role = str(message.get("role") or "user")
            text = str(message.get("content") or "")
            if role == "system":
                system_parts.append(text)
            else:
                contents.append(
                    {
                        "role": "model" if role == "assistant" else "user",
                        "parts": [{"text": text}],
                    }
                )
        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if web_search:
            body["tools"] = [{"google_search": {}}]
        return body

    @staticmethod
    def _daily_limit(payload: Any, message: str) -> bool:
        if looks_like_daily_limit(message):
            return True
        if isinstance(payload, dict):
            try:
                return looks_like_daily_limit(json.dumps(payload, ensure_ascii=False))
            except (TypeError, ValueError):
                return False
        return False

    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        web_search: bool,
        max_tokens: int,
    ) -> str:
        body = self._build_body(messages, web_search=web_search, max_tokens=max_tokens)
        url = f"{API_BASE}/models/{model}:generateContent"

        for attempt in range(self.settings.max_retries + 1):
            try:
                response = self.session.post(
                    url,
                    headers=self._headers(),
                    json=body,
                    timeout=self.timeout,
                )
            except Exception as exc:
                raise ProviderError(
                    f"Gemini {model}: verzoek mislukt ({type(exc).__name__})"
                ) from exc

            if response.status_code == 429:
                try:
                    payload = response.json()
                except Exception:
                    payload = {}
                error = payload.get("error") if isinstance(payload, dict) else None
                message = str(error.get("message", "")) if isinstance(error, dict) else ""
                if self._daily_limit(payload, message):
                    self.exhausted.add(model)
                    raise ModelExhausted(f"Gemini {model}: daglimiet bereikt")
                if attempt < self.settings.max_retries:
                    delay = retry_delay_from_response(response, message, self.settings, payload)
                    print(f"Waarschuwing: Gemini {model}: tijdelijke rate limit; wacht {delay}s")
                    time.sleep(delay)
                    continue
                raise ProviderError(
                    f"Gemini {model}: tijdelijke rate limit na {attempt + 1} pogingen"
                )
            if not response.ok:
                raise ProviderError(f"Gemini {model}: HTTP {response.status_code}")

            try:
                payload = response.json()
                candidates = payload["candidates"]
                parts = candidates[0]["content"]["parts"]
                text = "".join(
                    str(part.get("text") or "")
                    for part in parts
                    if isinstance(part, dict) and not part.get("thought")
                )
                return text
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise ProviderError(f"Gemini {model}: onverwacht antwoordformaat") from exc
        raise ProviderError(f"Gemini {model}: geen pogingen uitgevoerd")
