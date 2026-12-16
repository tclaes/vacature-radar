"""Fallback-client over geordende LLM-providers."""

from __future__ import annotations

import os
from typing import Any, Mapping

from .config import Config, ProviderConfig
from .providers import GeminiProvider, GroqProvider, Provider, ProviderError
from .providers.base import AllModelsUnavailable

PROVIDER_CLASSES = {
    "groq": GroqProvider,
    "gemini": GeminiProvider,
}


class FallbackClient:
    """Probeert modellen binnen een provider en schakelt daarna door naar de volgende."""

    def __init__(self, config: Config, providers: list[Provider]) -> None:
        self.config = config
        self.providers = providers
        self.skipped: set[tuple[str, str]] = set()

    @classmethod
    def from_environment(
        cls,
        config: Config,
        session: Any | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> "FallbackClient":
        env = os.environ if environ is None else environ
        providers: list[Provider] = []
        expected: list[str] = []
        for item in config.providers:
            if not item.enabled:
                continue
            expected.append(item.key_env)
            key = str(env.get(item.key_env, "") or "")
            if not key:
                print(
                    f"Waarschuwing: {item.key_env} ontbreekt; provider {item.name} wordt overgeslagen"
                )
                continue
            provider_cls = PROVIDER_CLASSES.get(item.name)
            if provider_cls is None:
                raise ProviderError(f"Onbekende provider: {item.name}")
            providers.append(provider_cls(key, item, config.settings, session=session))
        if not providers:
            names = ", ".join(expected) or "GROQ_API_KEY, GEMINI_API_KEY"
            raise ProviderError(f"Geen API-sleutel ingesteld; verwachte omgevingsvariabelen: {names}")
        return cls(config, providers)

    def available_models(self) -> dict[str, set[str] | None]:
        results: dict[str, set[str] | None] = {}
        for provider in self.providers:
            try:
                results[provider.name] = provider.available_models()
            except Exception as exc:
                print(
                    f"Waarschuwing: modellenlijst van {provider.name} niet opvraagbaar "
                    f"({type(exc).__name__}); gebruik configuratie"
                )
                results[provider.name] = None
        return results

    def chat_with_fallback(
        self,
        messages: list[dict[str, str]],
        *,
        kind: str = "text",
        web_search: bool = False,
        max_tokens: int = 3000,
    ) -> tuple[str, str]:
        last_error: ProviderError | None = None
        for provider in self.providers:
            skip_key = (provider.name, kind)
            if skip_key in self.skipped:
                continue
            models = provider.models_for(kind)
            if not models:
                self.skipped.add(skip_key)
                continue
            for model in models:
                try:
                    return (
                        provider.chat(
                            model, messages, web_search=web_search, max_tokens=max_tokens
                        ),
                        model,
                    )
                except ProviderError as exc:
                    last_error = exc
                    print(f"Waarschuwing: {exc}")
            if not provider.models_for(kind):
                self.skipped.add(skip_key)
        raise AllModelsUnavailable(
            f"Geen model beschikbaar voor {kind}: {last_error or 'geen modellen'}"
        )
