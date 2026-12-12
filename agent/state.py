"""Permanente historie en tijdvak-registratie."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .models import Job

DEFAULT_PATH = "data/jobs.json"


class State:
    def __init__(self, data: dict[str, Any], path: str | Path = DEFAULT_PATH) -> None:
        self.path = Path(path)
        self.version = int(data.get("version", 1))
        self.seen: dict[str, dict[str, Any]] = data.get("seen", {})
        self.slots: dict[str, list[int]] = data.get("slots", {})
        self.last_run: str = data.get("last_run", "")
        if not isinstance(self.seen, dict):
            self.seen = {}
        if not isinstance(self.slots, dict):
            self.slots = {}

    @classmethod
    def load(cls, path: str | Path = DEFAULT_PATH) -> "State":
        state_path = Path(path)
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("root is geen object")
        except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
            if state_path.exists():
                print(f"Waarschuwing: historie {state_path} kon niet worden gelezen ({exc}); lege historie gebruikt")
            return cls({}, path)
        return cls(data, path)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "last_run": self.last_run,
            "slots": self.slots,
            "seen": self.seen,
        }
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @property
    def seen_keys(self) -> set[str]:
        return set(self.seen)

    def slot_done(self, day: str, slot_id: int) -> bool:
        return slot_id in self.slots.get(day, [])

    def mark_slot(self, day: str, slot_id: int) -> None:
        slots = self.slots.setdefault(day, [])
        if slot_id not in slots:
            slots.append(slot_id)
        self.slots[day] = sorted(slots)

    def add_jobs(self, jobs: list[Job], day: str) -> None:
        for job in jobs:
            self.seen[job.dedupe_key] = {
                "first_seen": day,
                "title": job.title,
                "company": job.company,
                "source": job.source,
                "url": job.url,
                "score": job.score,
                "reason": job.reason,
                "missing_skills": job.missing_skills,
                "score_source": job.score_source,
                "relevant": job.relevant,
            }

    def prune(self, today: date, keep_days: int) -> int:
        cutoff = today - timedelta(days=keep_days)
        removed = 0
        for key, entry in list(self.seen.items()):
            try:
                first_seen = date.fromisoformat(str(entry.get("first_seen", ""))[:10])
            except ValueError:
                continue
            if first_seen < cutoff:
                del self.seen[key]
                removed += 1
        for day in list(self.slots):
            if day < cutoff.isoformat():
                del self.slots[day]
        return removed
