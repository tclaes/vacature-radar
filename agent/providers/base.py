"""Gedeeld providercontract, foutklassen en hulpfuncties."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any

import requests

from ..config import ProviderConfig, Settings


class ProviderError(RuntimeError):
    """Fout bij een provideraanroep, zonder gevoelige waarden."""


class ModelExhausted(ProviderError):
    """Het model heeft zijn daglimiet bereikt."""


class AllModelsUnavailable(ProviderError):
    """Geen enkel geconfigureerd model is bruikbaar."""


def _parse_seconds(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    match = re.fullmatch(r"(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?", text, re.IGNORECASE)
    if match and (match.group(1) or match.group(2)):
        return float(match.group(1) or 0) * 60 + float(match.group(2) or 0)
    return None


def header_value(response: Any, name: str) -> str | None:
    headers = getattr(response, "headers", None) or {}
    if not hasattr(headers, "items"):
        return None
    for key, value in headers.items():
        if str(key).casefold() == name.casefold():
            return str(value)
    return None


def retry_delay_from_response(response: Any, message: str, settings: Settings, payload: Any = None) -> int:
    """Bepaalt de wachttijd bij een tijdelijke 429, begrensd tot de configuratie."""
    cap = settings.max_retry_wait_seconds
    if cap <= 0:
        return 0

    seconds: float | None = None
    header = header_value(response, "Retry-After")
    if header:
        seconds = _parse_seconds(header)

    if seconds is None and isinstance(payload, dict):
        error = payload.get("error")
        details = error.get("details") if isinstance(error, dict) else None
        if isinstance(details, list):
            for detail in details:
                if not isinstance(detail, dict):
                    continue
                for key in ("retryDelay", "retry_delay"):
                    if key in detail:
                        seconds = _parse_seconds(detail[key])
                        if seconds is not None:
                            break
                if seconds is not None:
                    break

    if seconds is None:
        match = re.search(
            r"(?:try again|retry)\s+in\s+(?:(\d+)\s*m)?\s*([\d.]+)\s*s",
            message,
            re.IGNORECASE,
        )
        if match:
            seconds = float(match.group(1) or 0) * 60 + float(match.group(2))

    if seconds is None:
        seconds = 2
    return max(1, min(int(seconds), cap))


def looks_like_daily_limit(text: str) -> bool:
    """Herkent een dagquotum in een foutmelding of foutdetails."""
    lowered = text.casefold()
    normalized = re.sub(r"[^a-z]", "", lowered)
    return any(
        marker in lowered
        for marker in ("daily", "per day", "per_day", "perday", "daglimiet", "requests per day")
    ) or "perday" in normalized


class Provider(ABC):
    name: str
    key_env: str

    def __init__(
        self,
        api_key: str,
        provider: ProviderConfig,
        settings: Settings,
        session: Any | None = None,
        timeout: int = 30,
    ) -> None:
        if not api_key:
            raise ProviderError(f"{self.key_env} ontbreekt of is leeg")
        self._api_key = api_key
        self.provider = provider
        self.settings = settings
        self.session = session or requests.Session()
        self.timeout = timeout
        self.exhausted: set[str] = set()
        self.available: set[str] | None = None
        self._warned_unavailable: set[str] = set()

    def _configured_models(self, kind: str) -> tuple[str, ...]:
        return self.provider.search_models if kind == "search" else self.provider.text_models

    def models_for(self, kind: str) -> list[str]:
        usable: list[str] = []
        for model in self._configured_models(kind):
            if self.available is not None and model not in self.available:
                if model not in self._warned_unavailable:
                    print(
                        f"Waarschuwing: {self.name}-model {model} is niet beschikbaar "
                        "en wordt overgeslagen"
                    )
                    self._warned_unavailable.add(model)
                continue
            if model in self.exhausted:
                continue
            usable.append(model)
        return usable

    @abstractmethod
    def available_models(self) -> set[str] | None:
        """Vraagt de beschikbare modellen op; geeft None bij een fout."""

    @abstractmethod
    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        web_search: bool,
        max_tokens: int,
    ) -> str:
        """Voert één chatopdracht uit met het opgegeven model."""

    def search(
        self,
        model: str,
        query: str,
        messages: list[dict[str, str]],
        *,
        domains: tuple[str, ...] = (),
        max_tokens: int,
    ) -> str:
        """Voert één zoekopdracht uit en geeft een JSON-object met vacatures terug."""
        return self.chat(model, messages, web_search=True, max_tokens=max_tokens)
