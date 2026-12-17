import json
from datetime import date, timedelta

from agent.config import load_config
from agent.discovery import (
    build_queries,
    extract_json_object,
    filter_jobs,
    normalize_jobs,
    parse_posted_date,
)
from agent.profile import load_profile

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 12)


def load():
    return load_config(ROOT / "config.json"), load_profile(ROOT / "tests" / "fixtures" / "profile.json")


def sample_payload(url="https://indeed.com/job/1", posted="2026-12-10"):
    return {
        "jobs": [
            {
                "title": "Senior Python Engineer",
                "company": "Acme",
                "location": "Belgium",
                "url": url,
                "posted": posted,
                "salary": "70k",
                "summary": "We use Python and SQL daily.",
            }
        ]
    }


def test_queries_only_for_enabled_platforms(tmp_path):
    config, profile = load()
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["platforms"][1]["enabled"] = False
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    queries = build_queries(load_config(path), profile, slot_id=0, today=TODAY)
    assert queries
    assert all("linkedin.com" not in query.text for query in queries)
    assert {query.platform for query in queries} == {"Indeed", "VDAB", "Glassdoor"}
    assert all(query.domain for query in queries)


def test_queries_rotate_by_slot():
    config, profile = load()
    first = build_queries(config, profile, slot_id=0, today=TODAY)
    second = build_queries(config, profile, slot_id=1, today=TODAY)
    assert first != second
    assert len(first) == len(config.platforms) * config.settings.searches_per_run


def test_extract_json_from_fenced_answer():
    text = 'Hier is het antwoord:\n```json\n{"jobs": [{"title": "A"}]}\n```\nBedankt.'
    assert extract_json_object(text)["jobs"][0]["title"] == "A"


def test_normalize_jobs_and_dates():
    jobs = normalize_jobs(sample_payload(), "Indeed", TODAY)
    assert len(jobs) == 1
    assert jobs[0].source == "Indeed"
    assert jobs[0].posted_date == date(2026, 12, 10)
    assert jobs[0].dedupe_key == "indeed.com/job/1"


def test_relative_and_text_dates():
    assert parse_posted_date("3 days ago", TODAY) == TODAY - timedelta(days=3)
    assert parse_posted_date("gisteren", TODAY) == TODAY - timedelta(days=1)
    assert parse_posted_date("Dec 4, 2026", TODAY) == date(2026, 12, 4)
    assert parse_posted_date("geen datum", TODAY) is None


def test_filter_drops_old_irrelevant_and_duplicates():
    config, profile = load()
    jobs = normalize_jobs(sample_payload(), "Indeed", TODAY)
    old = normalize_jobs(sample_payload(url="https://indeed.com/job/old", posted="2026-11-01"), "Indeed", TODAY)
    irrelevant = normalize_jobs(
        sample_payload(url="https://indeed.com/job/irrelevant") | {},
        "Indeed",
        TODAY,
    )
    irrelevant[0].title = "Building Architect"
    irrelevant[0].summary = "We are building architects and interior design."
    undated = normalize_jobs(
        sample_payload(url="https://indeed.com/job/undated", posted=""), "Indeed", TODAY
    )
    seen = {jobs[0].dedupe_key}
    kept, stats = filter_jobs(jobs + old + irrelevant + undated, config, profile, seen, TODAY)
    assert stats["old"] == 1
    assert stats["no_skill"] == 1
    assert stats["duplicate"] == 1
    assert [job.dedupe_key for job in kept] == ["indeed.com/job/undated"]


def test_pause_between_queries(monkeypatch):
    from dataclasses import replace

    from agent.discovery import Query, collect_jobs

    config, _profile = load()
    waits = []
    monkeypatch.setattr("agent.discovery.time.sleep", lambda seconds: waits.append(seconds))

    class Client:
        def search_with_fallback(self, *args, **kwargs):
            return '{"jobs":[]}', "fake-model"

    queries = [Query("Indeed", f"q{index}") for index in range(4)]
    collect_jobs(Client(), queries, config, TODAY)
    assert waits == [config.settings.delay_between_queries_seconds] * 3

    waits.clear()
    no_pause = replace(
        config,
        settings=replace(config.settings, delay_between_queries_seconds=0),
    )
    collect_jobs(Client(), queries, no_pause, TODAY)
    assert waits == []


def test_search_prompt_asks_for_unique_vacancy_urls():
    from agent.discovery import Query, build_search_messages

    messages = build_search_messages(Query("Indeed", "site:indeed.com Angular developer"), 10, TODAY)
    system = messages[0]["content"]
    user = messages[1]["content"]
    assert "5 en 10 unieke vacatures" in system
    assert "verschillende URL" in system
    assert "2026-12-12" in system
    assert "directe vacature-URL" in user


def test_search_terms_follow_config():
    config, profile = load()
    queries = build_queries(config, profile, slot_id=0, today=TODAY)
    enabled = sum(1 for platform in config.platforms if platform.enabled)
    assert len(queries) == enabled * config.settings.searches_per_run


def test_search_jobs_passes_query_and_domain_to_client():
    from agent.discovery import Query, search_jobs

    class Client:
        def __init__(self):
            self.calls = []

        def search_with_fallback(self, messages, query, domains=(), max_tokens=3000):
            self.calls.append((query, domains))
            return '{"jobs":[]}', "fake-model"

    config, _profile = load()
    client = Client()
    search_jobs(
        client,
        Query("LinkedIn", "site:linkedin.com/jobs Python developer", "linkedin.com/jobs"),
        config,
        TODAY,
    )
    assert client.calls == [
        ("site:linkedin.com/jobs Python developer", ("linkedin.com/jobs",))
    ]
