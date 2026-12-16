"""Rapport per run en samenvatting voor GitHub Actions."""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from typing import Any, Iterable

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _secret_values(secret: str | Iterable[str] | None) -> list[str]:
    if not secret:
        return []
    if isinstance(secret, str):
        candidates = [secret]
    else:
        try:
            candidates = [str(item) for item in secret]
        except TypeError:
            candidates = [str(secret)]
    values = {item for item in candidates if item}
    return sorted(values, key=len, reverse=True)


def sanitize(value: Any, secret: str | Iterable[str] | None = None) -> str:
    """Verwijdert e-mailadressen en bekende sleutels uit publieke tekst."""
    text = str(value or "")
    for item in _secret_values(secret):
        text = text.replace(item, "[geheim verwijderd]")
    text = html.escape(text)
    text = EMAIL_RE.sub("[e-mail verwijderd]", text)
    return text


def build_report(
    jobs: list[Any],
    stats: dict[str, int],
    day: str,
    slot: Any,
    errors: list[str],
    threshold: int,
    secrets: str | Iterable[str] | None = None,
) -> str:
    def clean(value: Any) -> str:
        return sanitize(value, secrets)

    relevant = [job for job in jobs if job.relevant]
    relevant = [job for job in jobs if job.relevant]
    lines = [
        "# Vacature Radar rapport",
        "",
        f"- Datum: {clean(day)}",
        f"- Tijdvak: {slot.id} ({clean(slot.label)})",
        f"- Zoekresultaten: {stats['found']}",
        f"- Nieuwe vacatures: {len(jobs)}",
        f"- Relevant (score >= {threshold}): {len(relevant)}",
        f"- Uitgesloten: oud {stats['old']}, geen vaardigheid {stats['no_skill']}, "
        f"uitsluiting {stats['excluded']}, duplicaat {stats['duplicate']}",
        "",
    ]
    if not jobs:
        lines.append("Geen nieuwe vacatures gevonden.")
    else:
        lines.extend(
            [
                "| Score | Titel | Bedrijf | Bron | Link |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for job in sorted(jobs, key=lambda item: item.score or 0, reverse=True):
            title = clean(job.title).replace("|", "\\|")
            company = clean(job.company).replace("|", "\\|")
            link = clean(job.url).replace("|", "\\|")
            lines.append(
                f"| {job.score} | {title} | {company} | {clean(job.source)} | {link} |"
            )
        lines.append("")
        for job in sorted(jobs, key=lambda item: item.score or 0, reverse=True):
            lines.extend(
                [
                    f"### {clean(job.title)} — {job.score}",
                    "",
                    f"- Reden: {clean(job.reason)}",
                    f"- Ontbrekende vaardigheden: {clean(', '.join(job.missing_skills) or 'geen')}",
                    f"- Scorebron: {clean(job.score_source or 'model')}",
                    "",
                ]
            )
    if errors:
        lines.extend(["## Waarschuwingen", ""])
        lines.extend(f"- {clean(error)}" for error in errors)
    lines.append("Controleer altijd de originele vacature voordat je solliciteert.")
    return "\n".join(lines) + "\n"


def write_report(content: str, day: str, slot_id: int, directory: str | Path = "reports") -> Path:
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"report-{day}-slot{slot_id}.md"
    path.write_text(content, encoding="utf-8")
    return path


def write_summary(content: str) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(content)
