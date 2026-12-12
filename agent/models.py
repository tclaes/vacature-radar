"""Gegevensstructuren voor gevonden en gescoorde vacatures."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass
class Job:
    title: str
    company: str
    location: str
    url: str
    posted: str = ""
    salary: str = ""
    summary: str = ""
    source: str = ""
    posted_date: date | None = None
    score: float | None = None
    reason: str = ""
    missing_skills: list[str] = field(default_factory=list)
    relevant: bool = False
    score_source: str = ""
    first_seen: str = ""

    @property
    def dedupe_key(self) -> str:
        """Stabiele sleutel op basis van de canonical URL, met fallback op inhoud."""
        if self.url:
            value = self.url.strip().lower()
            for prefix in ("https://", "http://"):
                if value.startswith(prefix):
                    value = value[len(prefix) :]
                    break
            if value.startswith("www."):
                value = value[4:]
            value = value.split("?")[0].split("#")[0].rstrip("/")
            if value:
                return value
        return "|".join(
            part.strip().casefold() for part in (self.title, self.company, self.location)
        )

    def to_dict(self) -> dict[str, Any]:
        """Publieke weergave: geen persoons- of sleutelgegevens."""
        return {
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "url": self.url,
            "posted": self.posted,
            "posted_date": self.posted_date.isoformat() if self.posted_date else "",
            "salary": self.salary,
            "summary": self.summary,
            "source": self.source,
            "score": self.score,
            "reason": self.reason,
            "missing_skills": self.missing_skills,
            "relevant": self.relevant,
            "score_source": self.score_source,
            "first_seen": self.first_seen,
        }
