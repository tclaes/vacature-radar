from datetime import date

from agent.config import load_config
from agent.models import Job
from agent.profile import load_profile
from agent.scoring import score_job

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT / "config.json")
PROFILE = load_profile(ROOT / "tests" / "fixtures" / "profile.json")


class FakeClient:
    def __init__(self, text=None, fail=False):
        self.text = text
        self.fail = fail
        self.calls = []

    def chat_with_fallback(self, messages, kind, web_search=False, max_tokens=3000):
        self.calls.append(kind)
        if self.fail:
            raise RuntimeError("no model available")
        return self.text, "fake-model"


def job(score=72):
    return Job(
        title="Senior Python Engineer",
        company="Acme",
        location="Belgium remote",
        url="https://indeed.com/job/1",
        posted="2026-12-10",
        summary="Python and SQL every day.",
        posted_date=date(2026, 12, 10),
    )


def test_model_score_has_reason_and_missing_skills():
    client = FakeClient('{"score": 72, "reason": "Sterke match", "missing_skills": ["React"]}')
    result = score_job(client, job(), PROFILE, CONFIG)
    assert result.score == 72
    assert result.reason == "Sterke match"
    assert result.missing_skills == ["React"]
    assert result.score_source == "model"
    assert result.relevant is True
    assert client.calls == ["text"]


def test_keyword_fallback_is_marked():
    result = score_job(FakeClient(fail=True), job(), PROFILE, CONFIG)
    assert result.score_source == "keyword-only"
    assert result.reason.startswith("Trefwoordscore")
    assert isinstance(result.missing_skills, list)


def test_score_below_threshold_is_not_relevant():
    client = FakeClient('{"score": 55, "reason": "Deels", "missing_skills": []}')
    result = score_job(client, job(), PROFILE, CONFIG)
    assert result.score == 55
    assert result.relevant is False


def test_invalid_json_uses_fallback():
    result = score_job(FakeClient("geen json"), job(), PROFILE, CONFIG)
    assert result.score_source == "keyword-only"
