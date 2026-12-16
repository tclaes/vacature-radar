"""Zoekopdrachten bouwen en zoekresultaten omzetten naar vacatures."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .config import Config
from .models import Job
from .profile import Profile


@dataclass(frozen=True)
class Query:
    platform: str
    text: str
    domain: str = ""


def build_queries(
    config: Config,
    profile: Profile,
    slot_id: int = 0,
    today: date | None = None,
) -> list[Query]:
    """Bouwt zoekopdrachten voor ingeschakelde platformen en roteert de zoektermen."""
    if today is None:
        today = date.today()
    searches = profile.searches
    if not searches:
        return []
    offset = (today.toordinal() * 4 + slot_id) % len(searches)
    amount = min(config.settings.searches_per_run, len(searches))
    selected = [searches[(offset + index) % len(searches)] for index in range(amount)]
    return [
        Query(platform.name, f"site:{platform.domain} {term}", platform.domain)
        for platform in config.platforms
        if platform.enabled
        for term in selected
    ]


def build_search_messages(query: Query, max_age_days: int, today: date) -> list[dict[str, str]]:
    """Bouwt de prompt die het model dwingt tot machine-leesbare vacatures."""
    system = (
        "Je bent een zoekassistent voor vacatures. Gebruik webzoeken en antwoord ALLÉÉN met "
        "een JSON-object, zonder uitleg of markdown. Format: "
        '{"jobs":[{"title":"","company":"","location":"","url":"","posted":"YYYY-MM-DD of 3 days ago",'
        '"salary":"","summary":"korte samenvatting met vaardigheden en ervaring"}]}. '
        f"Gebruik de datum van vandaag ({today.isoformat()}) om relatieve datums te berekenen. "
        f"Neem alleen publieke vacatures op die maximaal {max_age_days} dagen oud zijn. "
        "Lever tussen 5 en 10 unieke vacatures aan, elk met een verschillende URL. "
        "Vind je er minder, geef dan alles wat je wel vindt in plaats van een lege lijst. "
        "Verzin geen vacatures en sla geen resultaten over die aan de zoekopdracht voldoen."
    )
    user = (
        f"Zoek op het web naar vacatures voor: {query.text}. "
        "Geef elke gevonden vacature één keer terug, met de directe vacature-URL."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def extract_json_object(text: str) -> dict:
    """Pakt het eerste complete JSON-object uit een modelantwoord."""
    start = text.find("{")
    if start < 0:
        raise ValueError("Geen JSON-object gevonden in het antwoord")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : index + 1])
    raise ValueError("JSON-object is niet afgesloten")


_DATE_FORMATS = (
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
)


def parse_posted_date(value: str, today: date) -> date | None:
    """Herken ISO-datums, relatieve leeftijden en gangbare tekstuele datums."""
    text = str(value or "").strip()
    if not text:
        return None
    lowered = text.casefold()
    if lowered in {"today", "vandaag", "nu"}:
        return today
    if lowered in {"yesterday", "gisteren"}:
        return today - timedelta(days=1)
    relative = re.search(r"(\d+)\s*(?:days?|dagen?|dag)\s*ago", lowered)
    if relative:
        return today - timedelta(days=int(relative.group(1)))
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass
    for date_format in _DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None


def normalize_job(raw: dict, platform: str, today: date) -> Job | None:
    """Zet één zoekresultaat om naar een genormaliseerde vacature."""
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()
    if not title:
        return None
    posted = str(raw.get("posted") or "").strip()
    return Job(
        title=title,
        company=str(raw.get("company") or "").strip(),
        location=str(raw.get("location") or "").strip(),
        url=str(raw.get("url") or "").strip(),
        posted=posted,
        salary=str(raw.get("salary") or "").strip(),
        summary=str(raw.get("summary") or "").strip()[:1200],
        source=platform,
        posted_date=parse_posted_date(posted, today),
    )


def normalize_jobs(payload: dict, platform: str, today: date) -> list[Job]:
    raw_jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
    if not isinstance(raw_jobs, list):
        return []
    jobs = [normalize_job(raw, platform, today) for raw in raw_jobs]
    return [job for job in jobs if job is not None]


def is_fresh(job: Job, max_age_days: int, today: date) -> bool:
    if job.posted_date is None:
        return True
    age = (today - job.posted_date).days
    return -1 <= age <= max_age_days


def has_skill_match(job: Job, profile: Profile, required: bool) -> bool:
    if not required:
        return True
    skills = profile.core_skills + profile.ai_skills
    if not skills:
        return True
    text = f"{job.title} {job.summary}".casefold()
    return any(skill.casefold() in text for skill in skills)


def is_excluded(job: Job, profile: Profile) -> bool:
    text = f"{job.title} {job.summary}".casefold()
    return any(word.casefold() in text for word in profile.exclude_keywords)


def filter_jobs(
    jobs: list[Job],
    config: Config,
    profile: Profile,
    seen_keys: set[str],
    today: date | None = None,
) -> tuple[list[Job], dict[str, int]]:
    """Past versheid, vaardigheden, uitsluiting en deduplicatie toe."""
    if today is None:
        today = date.today()
    stats = {"found": len(jobs), "old": 0, "no_skill": 0, "excluded": 0, "duplicate": 0, "kept": 0}
    kept: list[Job] = []
    for job in jobs:
        if not is_fresh(job, config.settings.max_post_age_days, today):
            stats["old"] += 1
        elif not has_skill_match(job, profile, config.settings.require_skill_match):
            stats["no_skill"] += 1
        elif is_excluded(job, profile):
            stats["excluded"] += 1
        elif job.dedupe_key in seen_keys:
            stats["duplicate"] += 1
        else:
            seen_keys.add(job.dedupe_key)
            kept.append(job)
    stats["kept"] = len(kept)
    return kept, stats


def search_jobs(client, query: Query, config: Config, today: date) -> list[Job]:
    """Vraagt de zoekprovider om webzoekresultaten en normaliseert die."""
    messages = build_search_messages(query, config.settings.max_post_age_days, today)
    domains = (query.domain,) if query.domain else ()
    text, _model = client.search_with_fallback(
        messages, query=query.text, domains=domains, max_tokens=3000
    )
    return normalize_jobs(extract_json_object(text), query.platform, today)


def collect_jobs(
    client,
    queries: list[Query],
    config: Config,
    today: date,
    on_error=None,
) -> tuple[list[Job], list[str]]:
    """Voert alle zoekopdrachten uit; één fout breekt de rest niet af."""
    report_error = on_error or (lambda message: print(message))
    jobs: list[Job] = []
    errors: list[str] = []
    for index, query in enumerate(queries):
        if index and config.settings.delay_between_queries_seconds > 0:
            time.sleep(config.settings.delay_between_queries_seconds)
        try:
            jobs.extend(search_jobs(client, query, config, today))
        except Exception as exc:
            message = f"Waarschuwing: zoekopdracht voor {query.platform} faalde: {exc}"
            errors.append(message)
            report_error(message)
    return jobs, errors
