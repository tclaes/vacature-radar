from dataclasses import replace

import pytest

from agent.config import load_config
from agent.providers import GroqProvider, ModelExhausted, ProviderError

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "config.json")
GROQ = BASE.providers[0]


class Response:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class Session:
    def __init__(self, models, responses=None, fail_get=False):
        self.models = models
        self.responses = list(responses or [])
        self.fail_get = fail_get
        self.post_bodies = []

    def get(self, url, **kwargs):
        if self.fail_get:
            raise OSError("netwerk down")
        return Response(200, {"data": [{"id": model} for model in self.models]})

    def post(self, url, **kwargs):
        self.post_bodies.append(kwargs["json"])
        if self.responses:
            return self.responses.pop(0)
        return Response(200, {"choices": [{"message": {"content": "ok"}}]})


def make_provider(models=("model-a", "model-b"), settings=BASE.settings, session=None):
    provider_config = replace(GROQ, search_models=tuple(models), text_models=tuple(models))
    return GroqProvider("gsk_test", provider_config, settings, session)


def test_missing_key_names_variable_without_value():
    with pytest.raises(ProviderError, match="GROQ_API_KEY"):
        GroqProvider("", GROQ, BASE.settings)


def test_retired_model_is_skipped(capsys):
    provider_config = replace(GROQ, search_models=("openai/gpt-oss-120b", "retired-model"))
    session = Session(["openai/gpt-oss-120b"])
    client = GroqProvider("gsk_test", provider_config, BASE.settings, session)
    client.available_models()
    assert client.models_for("search") == ["openai/gpt-oss-120b"]
    assert "retired-model" in capsys.readouterr().out
    assert session.post_bodies == []


def test_unavailable_model_list_uses_config(capsys):
    session = Session([], fail_get=True)
    client = make_provider(session=session)
    assert client.available_models() is None
    assert "niet opvraagbaar" in capsys.readouterr().out
    assert client.models_for("search") == ["model-a", "model-b"]


def test_daily_limit_marks_model_exhausted():
    session = Session(
        ["model-a", "model-b"],
        [Response(429, {"error": {"message": "daily limit reached"}})],
    )
    client = make_provider(session=session)
    client.available_models()
    with pytest.raises(ModelExhausted):
        client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert "model-a" in client.exhausted
    assert client.models_for("search") == ["model-b"]


def test_retry_after_header_is_used(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.groq.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [
            Response(429, {"error": {"message": "rate limit"}}, {"Retry-After": "2"}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    client = make_provider(models=("model-a",), session=session)
    client.available_models()
    text = client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert text == "ok"
    assert waits == [2]
    assert "model-a" not in client.exhausted


def test_message_delay_is_used(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.groq.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [
            Response(429, {"error": {"message": "Please try again in 5s"}}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    client = make_provider(models=("model-a",), session=session)
    client.available_models()
    client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert waits == [5]


def test_retry_wait_is_capped(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.groq.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [
            Response(429, {"error": {"message": "try again in 300s"}}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    settings = replace(BASE.settings, max_retry_wait_seconds=3)
    client = make_provider(models=("model-a",), settings=settings, session=session)
    client.available_models()
    client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert waits == [3]


def test_daily_limit_does_not_wait(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.groq.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [Response(429, {"error": {"message": "daily limit reached"}}, {"Retry-After": "10"})],
    )
    client = make_provider(models=("model-a",), session=session)
    client.available_models()
    with pytest.raises(ModelExhausted):
        client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert waits == []


def test_temporary_retries_are_bounded_and_model_stays_usable(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.groq.time.sleep", lambda seconds: waits.append(seconds))
    limited = Response(429, {"error": {"message": "rate limit"}}, {"Retry-After": "1"})
    session = Session(["model-a"], [limited, limited, limited])
    client = make_provider(models=("model-a",), session=session)
    client.available_models()
    with pytest.raises(ProviderError, match="na 3 pogingen"):
        client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert waits == [1, 1]
    assert "model-a" not in client.exhausted
    assert len(session.post_bodies) == 3


def test_network_error_does_not_leak_key(monkeypatch):
    class FailingSession(Session):
        def post(self, url, **kwargs):
            raise OSError("verbinding verbroken")

    client = make_provider(models=("model-a",), session=FailingSession(["model-a"]))
    with pytest.raises(ProviderError) as excinfo:
        client.chat("model-a", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)
    assert "gsk_test" not in str(excinfo.value)


def test_web_search_request_contains_browser_tool():
    session = Session(["openai/gpt-oss-120b"])
    client = GroqProvider("gsk_test", GROQ, BASE.settings, session)
    client.chat(
        "openai/gpt-oss-120b", [{"role": "user", "content": "x"}], web_search=True, max_tokens=100
    )
    body = session.post_bodies[0]
    assert body["tools"] == [{"type": "browser_search"}]
    assert body["tool_choice"] == "required"
