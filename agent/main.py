"""CLI-entrypoint voor de Vacature Radar-agent."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, time

from .client import FallbackClient
from .config import PROVIDER_KEY_ENV, ConfigError, load_config
from .dashboard import write_dashboard
from .discovery import build_queries, collect_jobs, filter_jobs
from .profile import ProfileError, load_profile
from .providers.base import ProviderError
from .report import build_report, write_report, write_summary
from .schedule import select_slot
from .scoring import score_job
from .state import State


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Zoek en score vacatures met LLM-providers.")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--profile", default="profile.json")
    parser.add_argument("--state", default="data/jobs.json")
    parser.add_argument("--reports-dir", default="reports")
    parser.add_argument("--site-dir", default="site")
    parser.add_argument("--slot", type=int, help="Tijdvak om te verwerken (0-3)")
    parser.add_argument("--hour", type=int, help="Burgerlijk uur voor simulatie (0-23)")
    parser.add_argument("--date", help="Peildatum in YYYY-MM-DD (voor tests en simulatie)")
    parser.add_argument("--force", action="store_true", help="Verwerk een tijdvak opnieuw")
    parser.add_argument("--dry-run", action="store_true", help="Toon zoekopdrachten zonder API-aanroepen")
    return parser


def run(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    profile = load_profile(args.profile)
    today = date.fromisoformat(args.date) if args.date else date.today()
    now = datetime.combine(today, time(hour=args.hour)) if args.hour is not None else datetime.now()
    state = State.load(args.state)

    selection = select_slot(state, config, now, requested=args.slot, force=args.force)
    queries = build_queries(config, profile, selection.slot.id if selection.slot else 0, today)
    if args.dry_run:
        print(f"Peildatum {today.isoformat()}, tijdvak {selection.reason}: {len(queries)} zoekopdrachten")
        for query in queries:
            print(f"- [{query.platform}] {query.text}")
        return 0
    if selection.slot is None:
        print(selection.reason)
        return 0

    secrets = [os.environ.get(var, "") for var in PROVIDER_KEY_ENV.values()]
    client = FallbackClient.from_environment(config)
    client.available_models()
    raw_jobs, errors = collect_jobs(client, queries, config, today)
    kept, stats = filter_jobs(raw_jobs, config, profile, state.seen_keys, today)
    for job in kept:
        score_job(client, job, profile, config)

    day = today.isoformat()
    state.add_jobs(kept, day)
    state.prune(today, config.settings.keep_days)
    state.mark_slot(day, selection.slot.id)
    state.last_run = datetime.now().isoformat(timespec="seconds")
    state.save()

    report = build_report(
        kept,
        stats,
        day,
        selection.slot,
        errors,
        config.settings.score_threshold,
        secrets=secrets,
    )
    path = write_report(report, day, selection.slot.id, args.reports_dir)
    write_summary(report)
    write_dashboard(
        state.seen,
        config.settings.dashboard_min_score,
        state.last_run,
        args.site_dir,
        secret=secrets,
    )
    relevant = sum(1 for job in kept if job.relevant)
    print(f"{selection.reason}: {stats['found']} resultaten, {len(kept)} nieuw, {relevant} relevant")
    print(f"Rapport: {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except (ConfigError, ProfileError, ProviderError) as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
