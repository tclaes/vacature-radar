"""Rapport per run en samenvatting voor GitHub Actions."""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from typing import Any

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def sanitize(value: Any, secret: str | None = None) -> str:
    """Verwijdert e-mailadressen en een bekende sleutel uit publieke tekst."""
    text = html.escape(str(value or ""))
    text = EMAIL_RE.sub("[e-mail verwijderd]", text)
    if secret:
        text = text.replace(secret, "[geheim verwijderd]")
    return text


def build_report(
    jobs: list[Any],
    stats: dict[str, int],
    day: str,
    slot: Any,
    errors: list[str],
    threshold: int,
) -> str:
    relevant = [job for job in jobs if job.relevant]
    lines = [
        "# Vacature Radar rapport",
        "",
        f"- Datum: {day}",
        f"- Tijdvak: {slot.id} ({slot.label})",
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
            title = sanitize(job.title).replace("|", "\\|")
            company = sanitize(job.company).replace("|", "\\|")
            link = sanitize(job.url).replace("|", "\\|")
            lines.append(
                f"| {job.score} | {title} | {company} | {sanitize(job.source)} | {link} |"
            )
        lines.append("")
        for job in sorted(jobs, key=lambda item: item.score or 0, reverse=True):
            lines.extend(
                [
                    f"### {sanitize(job.title)} — {job.score}",
                    "",
                    f"- Reden: {sanitize(job.reason)}",
                    f"- Ontbrekende vaardigheden: {sanitize(', '.join(job.missing_skills) or 'geen')}",
                    f"- Scorebron: {sanitize(job.score_source or 'model')}",
                    "",
                ]
            )
    if errors:
        lines.extend(["## Waarschuwingen", ""])
        lines.extend(f"- {sanitize(error)}" for error in errors)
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
