"""Scoren van vacatures tegen het profiel, met trefwoord fallback."""

from __future__ import annotations

from .config import Config
from .discovery import extract_json_object
from .models import Job
from .profile import Profile


def build_score_messages(job: Job, profile: Profile) -> list[dict[str, str]]:
    system = (
        "Je beoordeelt hoe goed een vacature past bij een kandidaat. Antwoord ALLÉÉN met een "
        'JSON-object: {"score": 0-100, "reason": "korte reden", "missing_skills": ["..."]}. '
        "Wees eerlijk en specifiek. Gebruik geen persoonsgegevens in de reden."
    )
    user = (
        f"Kandidaat:\n"
        f"- Rollen: {', '.join(profile.roles)}\n"
        f"- Profiel: {profile.summary}\n"
        f"- Vaardigheden: {', '.join(profile.core_skills + profile.ai_skills)}\n"
        f"- Locatie: {profile.location}\n"
        f"- Salarisminimum: {profile.salary_floor}\n"
        f"- Uitsluitingen: {', '.join(profile.exclude_keywords) or 'geen'}\n\n"
        f"Vacature:\n"
        f"- Titel: {job.title}\n"
        f"- Bedrijf: {job.company}\n"
        f"- Locatie: {job.location}\n"
        f"- Salaris: {job.salary or 'niet vermeld'}\n"
        f"- Omschrijving: {job.summary}\n"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def keyword_score(job: Job, profile: Profile) -> tuple[int, str, list[str]]:
    """Berekent een transparante score op basis van vaardigheden, rol en locatie."""
    skills = profile.core_skills + profile.ai_skills
    text = f"{job.title} {job.summary}".casefold()
    matched = [skill for skill in skills if skill.casefold() in text]
    missing = [skill for skill in skills if skill not in matched]
    if skills:
        score = round(100 * len(matched) / len(skills))
    else:
        score = 0
    if any(role.casefold() in job.title.casefold() for role in profile.roles):
        score += 15
    location = job.location.casefold()
    if profile.location.casefold().split(" - ")[0] in location or "remote" in location:
        score += 10
    score = max(0, min(score, 100))
    reason = (
        f"Trefwoordscore: {len(matched)}/{len(skills)} vaardigheden gevonden"
        + ("; rol past" if any(r.casefold() in job.title.casefold() for r in profile.roles) else "")
    )
    return score, reason, missing


def score_job(client, job: Job, profile: Profile, config: Config) -> Job:
    """Scoret één vacature en valt terug op trefwoorden als het model faalt."""
    try:
        text, _model = client.chat_with_fallback(
            build_score_messages(job, profile), kind="text", web_search=False, max_tokens=800
        )
        payload = extract_json_object(text)
        raw_score = payload.get("score")
        if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
            raise ValueError("score ontbreekt of is geen getal")
        score = max(0, min(100, round(float(raw_score))))
        reason = str(payload.get("reason") or "Geen reden opgegeven")[:400]
        raw_missing = payload.get("missing_skills") or []
        missing = [str(item) for item in raw_missing] if isinstance(raw_missing, list) else []
        score_source = "model"
    except Exception:
        score, reason, missing = keyword_score(job, profile)
        score_source = "keyword-only"

    job.score = score
    job.reason = reason
    job.missing_skills = missing
    job.score_source = score_source
    job.relevant = score >= config.settings.score_threshold
    return job
