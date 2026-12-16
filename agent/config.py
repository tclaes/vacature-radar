"""Laden en valideren van config.json."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROVIDER_KEY_ENV = {
    "groq": "GROQ_API_KEY",
    "tavily": "TAVILY_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


class ConfigError(ValueError):
    """Ongeldige of ontbrekende configuratie."""


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    enabled: bool
    search_models: tuple[str, ...]
    text_models: tuple[str, ...]

    @property
    def key_env(self) -> str:
        return PROVIDER_KEY_ENV[self.name]


@dataclass(frozen=True)
class Platform:
    name: str
    domain: str
    enabled: bool


@dataclass(frozen=True)
class Slot:
    id: int
    label: str
    start_hour: int
    end_hour: int


@dataclass(frozen=True)
class Settings:
    score_threshold: int
    max_post_age_days: int
    keep_days: int
    searches_per_run: int
    max_retries: int
    max_retry_wait_seconds: int
    delay_between_queries_seconds: int
    require_skill_match: bool
    dashboard_min_score: int
    slots: tuple[Slot, ...]


@dataclass(frozen=True)
class Config:
    settings: Settings
    platforms: tuple[Platform, ...]
    providers: tuple[ProviderConfig, ...]


def _field(data: dict[str, Any], key: str, path: str) -> Any:
    if key not in data:
        raise ConfigError(f"{path}: veld '{key}' ontbreekt")
    return data[key]


def _integer(data: dict[str, Any], key: str, path: str, minimum: int, maximum: int) -> int:
    value = _field(data, key, path)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ConfigError(f"{path}.{key} moet een geheel getal tussen {minimum} en {maximum} zijn")
    return value


def _boolean(data: dict[str, Any], key: str, path: str) -> bool:
    value = _field(data, key, path)
    if not isinstance(value, bool):
        raise ConfigError(f"{path}.{key} moet waar of onwaar zijn")
    return value


def _string_list(
    data: dict[str, Any], key: str, path: str, *, allow_empty: bool = False
) -> tuple[str, ...]:
    value = _field(data, key, path)
    if not isinstance(value, list) or (not value and not allow_empty):
        suffix = "een lijst" if allow_empty else "een niet-lege lijst"
        raise ConfigError(f"{path}.{key} moet {suffix} zijn")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ConfigError(f"{path}.{key} mag alleen niet-lege teksten bevatten")
    return tuple(value)


def _parse_slots(raw: Any, path: str) -> tuple[Slot, ...]:
    if not isinstance(raw, list) or len(raw) != 4:
        raise ConfigError(f"{path}.slots moet precies vier tijdvakken bevatten")
    slots: list[Slot] = []
    seen: set[int] = set()
    for index, item in enumerate(raw):
        slot_path = f"{path}.slots[{index}]"
        if not isinstance(item, dict):
            raise ConfigError(f"{slot_path} moet een object zijn")
        slot_id = _integer(item, "id", slot_path, 0, 3)
        if slot_id in seen:
            raise ConfigError(f"{slot_path}.id is dubbel: {slot_id}")
        seen.add(slot_id)
        label = _field(item, "label", slot_path)
        if not isinstance(label, str) or not label.strip():
            raise ConfigError(f"{slot_path}.label moet een niet-lege tekst zijn")
        start = _integer(item, "start_hour", slot_path, 0, 23)
        end = _integer(item, "end_hour", slot_path, 0, 23)
        if start > end:
            raise ConfigError(f"{slot_path}: start_hour moet vóór end_hour liggen")
        slots.append(Slot(slot_id, label, start, end))
    return tuple(slots)


def _parse_providers(raw: Any, path: str) -> tuple[ProviderConfig, ...]:
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"{path}: providers moet een niet-lege lijst zijn")
    providers: list[ProviderConfig] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        provider_path = f"{path}: providers[{index}]"
        if not isinstance(item, dict):
            raise ConfigError(f"{provider_path} moet een object zijn")
        name = _field(item, "name", provider_path)
        if not isinstance(name, str) or name not in PROVIDER_KEY_ENV:
            raise ConfigError(
                f"{provider_path}.name moet een van {', '.join(sorted(PROVIDER_KEY_ENV))} zijn"
            )
        if name in seen:
            raise ConfigError(f"{provider_path}.name is dubbel: {name}")
        seen.add(name)
        search_models = _string_list(item, "search_models", provider_path, allow_empty=True)
        text_models = _string_list(item, "text_models", provider_path, allow_empty=True)
        if not search_models and not text_models:
            raise ConfigError(
                f"{provider_path}: search_models en text_models mogen niet beide leeg zijn"
            )
        if name == "tavily" and text_models:
            raise ConfigError(
                f"{provider_path}: tavily ondersteunt alleen zoeken; text_models moet leeg zijn"
            )
        providers.append(
            ProviderConfig(
                name=name,
                enabled=_boolean(item, "enabled", provider_path),
                search_models=search_models,
                text_models=text_models,
            )
        )
    if not any(provider.search_models for provider in providers):
        raise ConfigError(f"{path}: ten minste één provider moet search_models hebben")
    return tuple(providers)


def load_config(path: str | Path = "config.json") -> Config:
    """Leest config.json en faalt met een duidelijke boodschap bij fouten."""
    config_path = Path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Configuratiebestand {config_path} ontbreekt") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Configuratiebestand {config_path} is geen geldige JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Configuratiebestand {config_path} moet een JSON-object zijn")

    settings_path = f"{config_path}: settings"
    raw_settings = _field(data, "settings", str(config_path))
    if not isinstance(raw_settings, dict):
        raise ConfigError(f"{settings_path} moet een object zijn")

    settings = Settings(
        score_threshold=_integer(raw_settings, "score_threshold", settings_path, 0, 100),
        max_post_age_days=_integer(raw_settings, "max_post_age_days", settings_path, 1, 365),
        keep_days=_integer(raw_settings, "keep_days", settings_path, 1, 3650),
        searches_per_run=_integer(raw_settings, "searches_per_run", settings_path, 1, 50),
        max_retries=_integer(raw_settings, "max_retries", settings_path, 0, 10),
        max_retry_wait_seconds=_integer(raw_settings, "max_retry_wait_seconds", settings_path, 0, 300),
        delay_between_queries_seconds=_integer(raw_settings, "delay_between_queries_seconds", settings_path, 0, 60),
        require_skill_match=_boolean(raw_settings, "require_skill_match", settings_path),
        dashboard_min_score=_integer(raw_settings, "dashboard_min_score", settings_path, 0, 100),
        slots=_parse_slots(_field(raw_settings, "slots", settings_path), settings_path),
    )

    raw_platforms = _field(data, "platforms", str(config_path))
    if not isinstance(raw_platforms, list) or not raw_platforms:
        raise ConfigError(f"{config_path}: platforms moet een niet-lege lijst zijn")
    platforms: list[Platform] = []
    for index, item in enumerate(raw_platforms):
        platform_path = f"{config_path}: platforms[{index}]"
        if not isinstance(item, dict):
            raise ConfigError(f"{platform_path} moet een object zijn")
        name = _field(item, "name", platform_path)
        domain = _field(item, "domain", platform_path)
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"{platform_path}.name moet een niet-lege tekst zijn")
        if not isinstance(domain, str) or not domain.strip():
            raise ConfigError(f"{platform_path}.domain moet een niet-lege tekst zijn")
        platforms.append(Platform(name, domain, _boolean(item, "enabled", platform_path)))

    providers = _parse_providers(_field(data, "providers", str(config_path)), str(config_path))

    return Config(
        settings=settings,
        platforms=tuple(platforms),
        providers=providers,
    )
