from pathlib import Path

from agent import main as main_module

ROOT = Path(__file__).resolve().parents[1]


class FakeClient:
    def __init__(self, config):
        self.config = config

    @classmethod
    def from_environment(cls, config, session=None):
        return cls(config)

    def available_models(self):
        return {"groq": {"fake-model"}, "gemini": {"fake-model"}}

    def search_with_fallback(self, messages, query, domains=(), max_tokens=3000):
        return (
            '{"jobs":[{"title":"Senior Python Engineer","company":"Acme",'
            '"location":"Belgium remote","url":"https://indeed.com/job/1",'
            '"posted":"2026-12-10","summary":"Python and SQL"}]}',
            "fake-model",
        )

    def chat_with_fallback(self, messages, kind, web_search=False, max_tokens=3000):
        return (
            '{"score":80,"reason":"Goed gsk_testsecret tvly_testsecret AIza_testsecret",'
            '"missing_skills":[]}',
            "fake-model",
        )


def test_end_to_end_with_mocked_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "FallbackClient", FakeClient)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_testsecret")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly_testsecret")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_testsecret")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    result = main_module.main(
        [
            "--date", "2026-12-12",
            "--profile", str(ROOT / "tests" / "fixtures" / "profile.json"),
            "--hour", "9",
            "--force",
            "--slot", "0",
            "--state", str(tmp_path / "state.json"),
            "--reports-dir", str(tmp_path / "reports"),
            "--site-dir", str(tmp_path / "site"),
        ]
    )

    assert result == 0
    assert (tmp_path / "state.json").exists()
    report = (tmp_path / "reports" / "report-2026-12-12-slot0.md").read_text(encoding="utf-8")
    assert "Python Engineer" in report
    assert "Relevant (score >= 60): 1" in report
    assert summary.read_text(encoding="utf-8") == report
    html = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    public_json = (tmp_path / "site" / "jobs.json").read_text(encoding="utf-8")
    assert "Open vacature" in html
    for text in (html, public_json, report):
        assert "gsk_testsecret" not in text
        assert "tvly_testsecret" not in text
        assert "AIza_testsecret" not in text


def test_missing_all_keys_exits_with_error(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = main_module.main(
        [
            "--date", "2026-12-12",
            "--profile", str(ROOT / "tests" / "fixtures" / "profile.json"),
            "--hour", "9",
            "--force",
            "--slot", "0",
            "--state", str(tmp_path / "state.json"),
            "--reports-dir", str(tmp_path / "reports"),
            "--site-dir", str(tmp_path / "site"),
        ]
    )
    assert result == 1
    error = capsys.readouterr().err
    assert "GROQ_API_KEY" in error
    assert "TAVILY_API_KEY" in error
    assert "GEMINI_API_KEY" in error
