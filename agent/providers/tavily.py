"""Tavily-provider voor webzoekopdrachten zonder LLM-modellen."""

from __future__ import annotations

import json
import time
from typing import Any

from ..config import ProviderConfig, Settings
from .base import (
    ModelExhausted,
    Provider,
    ProviderError,
    retry_delay_from_response,
)

API_URL = "https://api.tavily.com/search"
SEARCH_DEPTHS = {"basic", "fast", "ultra-fast", "advanced"}


class TavilyProvider(Provider):
    name = "tavily"
    key_env = "TAVILY_API_KEY"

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
        """Tavily kent geen modellenlijst; de configuratie bepaalt de zoekdiepte."""
        return None

    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        web_search: bool,
        max_tokens: int,
    ) -> str:
        raise ProviderError("Tavily ondersteunt alleen zoekopdrachten")

    @staticmethod
    def _error_message(payload: Any) -> str:
        if isinstance(payload, dict):
            detail = payload.get("detail")
            if isinstance(detail, dict):
                return str(detail.get("error") or "")
            if isinstance(detail, str):
                return detail
            if isinstance(payload.get("error"), str):
                return str(payload["error"])
        return ""

    @staticmethod
    def _jobs_payload(results: Any) -> str:
        if not isinstance(results, list):
            raise ProviderError("Tavily: onverwacht antwoordformaat")
        jobs: list[dict[str, str]] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            url = str(item.get("url") or "").strip()
            if not title or not url:
                continue
            jobs.append(
                {
                    "title": title,
                    "company": "",
                    "location": "",
                    "url": url,
                    "posted": "",
                    "salary": "",
                    "summary": str(item.get("content") or "").strip()[:1200],
                }
            )
        return json.dumps({"jobs": jobs}, ensure_ascii=False)

    def search(
        self,
        model: str,
        query: str,
        messages: list[dict[str, str]],
        *,
        domains: tuple[str, ...] = (),
        max_tokens: int,
    ) -> str:
        search_depth = model if model in SEARCH_DEPTHS else "basic"
        body: dict[str, Any] = {
            "query": query,
            "search_depth": search_depth,
            "max_results": 10,
            "topic": "general",
            "include_answer": False,
        }
        include_domains = [domain.split("/")[0] for domain in domains if domain]
        if include_domains:
            body["include_domains"] = include_domains

        for attempt in range(self.settings.max_retries + 1):
            try:
                response = self.session.post(
                    API_URL,
                    headers=self._headers(),
                    json=body,
                    timeout=self.timeout,
                )
            except Exception as exc:
                raise ProviderError(
                    f"Tavily {model}: verzoek mislukt ({type(exc).__name__})"
                ) from exc

            try:
                payload = response.json()
            except Exception:
                payload = {}

            if response.status_code in (432, 433):
                self.exhausted.add(model)
                raise ModelExhausted(f"Tavily {model}: tegoed of planlimiet bereikt")
            if response.status_code == 429:
                message = self._error_message(payload)
                if attempt < self.settings.max_retries:
                    delay = retry_delay_from_response(response, message, self.settings, payload)
                    print(f"Waarschuwing: Tavily {model}: tijdelijke rate limit; wacht {delay}s")
                    time.sleep(delay)
                    continue
                raise ProviderError(
                    f"Tavily {model}: tijdelijke rate limit na {attempt + 1} pogingen"
                )
            if not response.ok:
                raise ProviderError(f"Tavily {model}: HTTP {response.status_code}")
            if not isinstance(payload, dict) or "results" not in payload:
                raise ProviderError(f"Tavily {model}: onverwacht antwoordformaat")
            return self._jobs_payload(payload.get("results"))
        raise ProviderError(f"Tavily {model}: geen pogingen uitgevoerd")
