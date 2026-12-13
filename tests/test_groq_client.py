from dataclasses import replace

import pytest

from agent.config import load_config
from agent.groq_client import AllModelsUnavailable, GroqClient, GroqError

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "config.json")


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


def test_missing_key_names_variable_without_value():
    with pytest.raises(GroqError, match="GROQ_API_KEY"):
        GroqClient("", BASE)


def test_retired_model_is_skipped(capsys):
    config = replace(BASE, search_models=("openai/gpt-oss-120b", "retired-model"))
    session = Session(["openai/gpt-oss-120b"])
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    text, model = client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search", web_search=True)
    assert model == "openai/gpt-oss-120b"
    assert text == "ok"
    assert "retired-model" in capsys.readouterr().out
    assert all(body["model"] != "retired-model" for body in session.post_bodies)


def test_unavailable_model_list_uses_config(capsys):
    session = Session([], fail_get=True)
    client = GroqClient("gsk_test", BASE, session)
    assert client.available_models() is None
    assert "niet opvraagbaar" in capsys.readouterr().out
    assert client._models_for("search")


def test_daily_limit_switches_model():
    config = replace(BASE, search_models=("model-a", "model-b"))
    session = Session(
        ["model-a", "model-b"],
        [
            Response(429, {"error": {"message": "daily limit reached"}}),
            Response(200, {"choices": [{"message": {"content": "tweede"}}]}),
        ],
    )
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    text, model = client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")
    assert (text, model) == ("tweede", "model-b")
    assert "model-a" in client.exhausted
    assert [body["model"] for body in session.post_bodies] == ["model-a", "model-b"]


def test_all_exhausted_raises():
    config = replace(BASE, search_models=("model-a",))
    session = Session(["model-a"], [Response(429, {"error": {"message": "daily limit reached"}})])
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    with pytest.raises(AllModelsUnavailable):
        client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")


def test_retry_after_header_is_used(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.groq_client.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [
            Response(429, {"error": {"message": "rate limit"}}, {"Retry-After": "2"}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    config = replace(BASE, search_models=("model-a",))
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    text, model = client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")
    assert (text, model) == ("ok", "model-a")
    assert waits == [2]
    assert "model-a" not in client.exhausted


def test_message_delay_is_used(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.groq_client.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [
            Response(429, {"error": {"message": "Please try again in 5s"}}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    config = replace(BASE, search_models=("model-a",))
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")
    assert waits == [5]


def test_retry_wait_is_capped(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.groq_client.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        ["model-a"],
        [
            Response(429, {"error": {"message": "try again in 300s"}}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    config = replace(
        BASE,
        search_models=("model-a",),
        settings=replace(BASE.settings, max_retry_wait_seconds=3),
    )
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")
    assert waits == [3]


def test_daily_limit_does_not_wait(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.groq_client.time.sleep", lambda seconds: waits.append(seconds))
    config = replace(BASE, search_models=("model-a", "model-b"))
    session = Session(
        ["model-a", "model-b"],
        [
            Response(429, {"error": {"message": "daily limit reached"}}, {"Retry-After": "10"}),
            Response(200, {"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")
    assert waits == []
    assert "model-a" in client.exhausted
    assert session.post_bodies[1]["model"] == "model-b"


def test_exhausted_temporary_retries_fall_back(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.groq_client.time.sleep", lambda seconds: waits.append(seconds))
    config = replace(BASE, search_models=("model-a", "model-b"))
    limited = Response(429, {"error": {"message": "rate limit"}}, {"Retry-After": "1"})
    session = Session(
        ["model-a", "model-b"],
        [limited, limited, limited, Response(200, {"choices": [{"message": {"content": "ok"}}]})],
    )
    client = GroqClient("gsk_test", config, session)
    client.available_models()
    text, model = client.chat_with_fallback([{"role": "user", "content": "x"}], kind="search")
    assert (text, model) == ("ok", "model-b")
    assert waits == [1, 1]
    assert "model-a" not in client.exhausted


def test_web_search_request_contains_browser_tool():
    session = Session(["openai/gpt-oss-120b"])
    client = GroqClient("gsk_test", BASE, session)
    client.chat("openai/gpt-oss-120b", [{"role": "user", "content": "x"}], web_search=True, max_tokens=100)
    body = session.post_bodies[0]
    assert body["tools"] == [{"type": "browser_search"}]
    assert body["tool_choice"] == "required"
