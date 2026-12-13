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
        return {"fake-model"}

    def chat_with_fallback(self, messages, kind, web_search=False, max_tokens=3000):
        if kind == "search":
            return (
                '{"jobs":[{"title":"Senior Python Engineer","company":"Acme",'
                '"location":"Belgium remote","url":"https://indeed.com/job/1",'
                '"posted":"2026-12-10","summary":"Python and SQL"}]}',
                "fake-model",
            )
        return '{"score":80,"reason":"Goed","missing_skills":[]}', "fake-model"


def test_end_to_end_with_mocked_groq(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "GroqClient", FakeClient)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_testsecret")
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
    assert "Open vacature" in html
    assert "gsk_testsecret" not in html
    assert "gsk_testsecret" not in report
