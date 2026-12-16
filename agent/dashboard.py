"""Statisch dashboard voor GitHub Pages."""

from __future__ import annotations

import json
from pathlib import Path
from string import Template
from typing import Any, Iterable

from .report import sanitize

PAGE = Template("""<!doctype html>
<html lang="nl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Vacature Radar</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 68rem; color: #18212b; }
    h1 { margin-bottom: .2rem; }
    p.meta { color: #5c6b7a; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border-bottom: 1px solid #dde3e9; padding: .55rem; text-align: left; vertical-align: top; }
    th { cursor: pointer; background: #f2f5f8; }
    a { color: #1663a8; }
    .empty { padding: 1.5rem 0; }
  </style>
</head>
<body>
  <h1>Vacature Radar</h1>
  <p class="meta">Bijgewerkt: $generated · $count vacatures · score ≥ $min_score</p>
  $body
  <script>
    document.querySelectorAll('th').forEach((th, index) => {
      th.addEventListener('click', () => {
        const table = th.closest('table');
        const rows = [...table.querySelectorAll('tbody tr')];
        const direction = th.dataset.dir === 'asc' ? -1 : 1;
        th.dataset.dir = direction === 1 ? 'asc' : 'desc';
        rows.sort((a, b) => direction * a.cells[index].textContent
          .localeCompare(b.cells[index].textContent, 'nl', { numeric: true }));
        rows.forEach(row => table.querySelector('tbody').appendChild(row));
      });
    });
  </script>
</body>
</html>
""")


def public_jobs(
    entries: dict[str, Any],
    min_score: int,
    secret: str | Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for entry in entries.values():
        if not isinstance(entry, dict):
            continue
        try:
            score = float(entry.get("score") or 0)
        except (TypeError, ValueError):
            score = 0
        if score < min_score:
            continue
        missing = entry.get("missing_skills") or []
        if not isinstance(missing, list):
            missing = []
        jobs.append(
            {
                "title": sanitize(entry.get("title"), secret),
                "company": sanitize(entry.get("company"), secret),
                "location": sanitize(entry.get("location"), secret),
                "source": sanitize(entry.get("source"), secret),
                "url": sanitize(entry.get("url"), secret),
                "score": score,
                "reason": sanitize(entry.get("reason"), secret),
                "missing_skills": [sanitize(item, secret) for item in missing],
                "first_seen": sanitize(entry.get("first_seen"), secret),
            }
        )
    jobs.sort(key=lambda item: (item["score"], item["first_seen"]), reverse=True)
    return jobs


def render_dashboard(jobs: list[dict[str, Any]], min_score: int, generated: str) -> str:
    if jobs:
        rows = "\n".join(
            "<tr>"
            f"<td>{job['score']:g}</td>"
            f"<td>{job['title']}</td>"
            f"<td>{job['company']}</td>"
            f"<td>{job['source']}</td>"
            f"<td><a href=\"{job['url']}\">Open vacature</a></td>"
            f"<td>{job['reason']}</td>"
            "</tr>"
            for job in jobs
        )
        body = (
            "<table><thead><tr><th>Score</th><th>Titel</th><th>Bedrijf</th>"
            f"<th>Bron</th><th>Link</th><th>Reden</th></tr></thead><tbody>{rows}</tbody></table>"
        )
    else:
        body = '<p class="empty">Nog geen vacatures gevonden.</p>'
    return PAGE.substitute(generated=generated, count=len(jobs), min_score=min_score, body=body)


def write_dashboard(
    entries: dict[str, Any],
    min_score: int,
    generated: str,
    directory: str | Path = "site",
    secret: str | Iterable[str] | None = None,
) -> Path:
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    jobs = public_jobs(entries, min_score, secret)
    (folder / "jobs.json").write_text(
        json.dumps(jobs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    path = folder / "index.html"
    path.write_text(render_dashboard(jobs, min_score, generated), encoding="utf-8")
    return path
