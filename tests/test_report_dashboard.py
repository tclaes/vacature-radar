from datetime import date

import yaml

from agent.dashboard import public_jobs, write_dashboard
from agent.models import Job
from agent.report import build_report, sanitize, write_report

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def sample_job():
    return Job(
        title="Python Engineer",
        company="Acme",
        location="Belgium",
        url="https://indeed.com/job/1",
        summary="Python",
        source="Indeed",
        score=80,
        reason="Sterke match",
        missing_skills=["React"],
        relevant=True,
        score_source="model",
    )


def test_report_without_results_is_explicit():
    report = build_report([], {"found": 0, "old": 0, "no_skill": 0, "excluded": 0, "duplicate": 0, "kept": 0},
                          "2026-12-12", type("Slot", (), {"id": 0, "label": "ochtend"})(), [], 60)
    assert "Geen nieuwe vacatures gevonden." in report
    assert "Tijdvak: 0 (ochtend)" in report


def test_report_with_results_contains_job_and_reason():
    report = build_report([sample_job()], {"found": 1, "old": 0, "no_skill": 0, "excluded": 0, "duplicate": 0, "kept": 1},
                          "2026-12-12", type("Slot", (), {"id": 1, "label": "middag"})(), [], 60)
    assert "Python Engineer" in report
    assert "Sterke match" in report
    assert "indeed.com/job/1" in report


def test_sanitize_removes_email_and_secrets():
    text = "Mail tom@example.com met gsk_geheim123 en AIza_geheim456"
    cleaned = sanitize(text, ["gsk_geheim123", "AIza_geheim456", ""])
    assert "tom@example.com" not in cleaned
    assert "gsk_geheim123" not in cleaned
    assert "AIza_geheim456" not in cleaned
    assert sanitize("geheim", None) == "geheim"
    assert sanitize("geheim", []) == "geheim"


def test_report_sanitizes_all_provider_secrets():
    job = sample_job()
    job.reason = "Reden met gsk_geheim123 en AIza_geheim456"
    job.title = "Engineer gsk_geheim123"
    errors = ["Fout met gsk_geheim123 en AIza_geheim456"]
    report = build_report(
        [job],
        {"found": 1, "old": 0, "no_skill": 0, "excluded": 0, "duplicate": 0, "kept": 1},
        "2026-12-12",
        type("Slot", (), {"id": 0, "label": "ochtend"})(),
        errors,
        60,
        secrets=["gsk_geheim123", "AIza_geheim456", ""],
    )
    assert "gsk_geheim123" not in report
    assert "AIza_geheim456" not in report


def test_dashboard_hides_personal_data_and_low_scores(tmp_path):
    secrets = ["gsk_geheim123", "AIza_geheim456", ""]
    entries = {
        "https://indeed.com/job/1": {
            "title": "Python Engineer",
            "company": "Acme",
            "source": "Indeed",
            "url": "https://indeed.com/job/1",
            "score": 80,
            "reason": "Mail tom@example.com met gsk_geheim123 en AIza_geheim456",
            "missing_skills": [],
            "first_seen": "2026-12-12",
        },
        "https://indeed.com/job/2": {
            "title": "Junior Engineer",
            "company": "Laag",
            "source": "Indeed",
            "url": "https://indeed.com/job/2",
            "score": 20,
            "reason": "Laag",
            "missing_skills": [],
            "first_seen": "2026-12-12",
        },
    }
    visible = public_jobs(entries, min_score=60, secret=secrets)
    assert len(visible) == 1
    path = write_dashboard(entries, 60, "2026-12-12T12:00:00", tmp_path, secret=secrets)
    html = path.read_text(encoding="utf-8")
    public_json = (tmp_path / "jobs.json").read_text(encoding="utf-8")
    for text in (html, public_json):
        assert "tom@example.com" not in text
        assert "gsk_geheim123" not in text
        assert "AIza_geheim456" not in text
        assert "Junior Engineer" not in text


def test_workflow_yaml_is_valid():
    path = ROOT / ".github/workflows/job-radar.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    triggers = data.get("on", data.get(True))
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers
    assert triggers["schedule"][0]["cron"] == "11 8-23 * * *"
    steps = data["jobs"]["scan"]["steps"]
    assert any(step.get("uses", "").startswith("actions/deploy-pages") for step in steps)
    run_step = next(step for step in steps if "agent.main" in step.get("run", ""))
    assert run_step["env"]["GROQ_API_KEY"] == "${{ secrets.GROQ_API_KEY }}"
    assert run_step["env"]["TAVILY_API_KEY"] == "${{ secrets.TAVILY_API_KEY }}"
    assert run_step["env"]["GEMINI_API_KEY"] == "${{ secrets.GEMINI_API_KEY }}"


def test_write_report_creates_file(tmp_path):
    path = write_report("inhoud", "2026-12-12", 0, tmp_path)
    assert path.exists()
    assert path.name == "report-2026-12-12-slot0.md"
