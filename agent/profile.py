"""Laden en valideren van profile.json."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ProfileError(ValueError):
    """Ongeldig of ontbrekend profiel."""


@dataclass(frozen=True)
class Profile:
    roles: tuple[str, ...]
    summary: str
    core_skills: tuple[str, ...]
    ai_skills: tuple[str, ...]
    location: str
    salary_floor: int
    exclude_keywords: tuple[str, ...]
    searches: tuple[str, ...]


def _string_list(data: dict[str, Any], key: str, path: str, *, allow_empty: bool = False) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list):
        raise ProfileError(f"Profielbestand {path}: veld '{key}' moet een lijst zijn")
    if not value and not allow_empty:
        raise ProfileError(f"Profielbestand {path}: veld '{key}' mag niet leeg zijn")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ProfileError(f"Profielbestand {path}: veld '{key}' mag alleen niet-lege teksten bevatten")
    return tuple(value)


def load_profile(path: str | Path = "profile.json") -> Profile:
    """Leest het profiel en weigert persoonsgegevens in deze publieke repo."""
    profile_path = Path(path)
    try:
        data = json.loads(profile_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ProfileError(f"Profielbestand {profile_path} ontbreekt") from exc
    except json.JSONDecodeError as exc:
        raise ProfileError(f"Profielbestand {profile_path} is geen geldige JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileError(f"Profielbestand {profile_path} moet een JSON-object zijn")

    for private_field in ("email", "phone", "name", "contact_email"):
        if private_field in data:
            raise ProfileError(
                f"Profielbestand {profile_path}: veld '{private_field}' is niet toegestaan in een publieke repo"
            )

    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ProfileError(f"Profielbestand {profile_path}: veld 'summary' moet een niet-lege tekst zijn")
    location = data.get("location")
    if not isinstance(location, str) or not location.strip():
        raise ProfileError(f"Profielbestand {profile_path}: veld 'location' moet een niet-lege tekst zijn")
    salary_floor = data.get("salary_floor")
    if isinstance(salary_floor, bool) or not isinstance(salary_floor, int) or salary_floor < 0:
        raise ProfileError(f"Profielbestand {profile_path}: veld 'salary_floor' moet een getal >= 0 zijn")

    return Profile(
        roles=_string_list(data, "roles", profile_path),
        summary=summary,
        core_skills=_string_list(data, "core_skills", profile_path),
        ai_skills=_string_list(data, "ai_skills", profile_path, allow_empty=True),
        location=location,
        salary_floor=salary_floor,
        exclude_keywords=_string_list(data, "exclude_keywords", profile_path, allow_empty=True),
        searches=_string_list(data, "searches", profile_path),
    )
