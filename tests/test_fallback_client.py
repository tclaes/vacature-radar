from dataclasses import replace

import pytest

from agent.client import FallbackClient
from agent.config import load_config
from agent.providers import (
    AllModelsUnavailable,
    GeminiProvider,
    GroqProvider,
    ProviderError,
)

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "config.json")
GROQ, GEMINI = BASE.providers


class Response:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class RoutingSession:
    def __init__(self, groq_responses=None, gemini_responses=None, fail_groq_models=False):
        self.groq_responses = list(groq_responses or [])
        self.gemini_responses = list(gemini_responses or [])
        self.fail_groq_models = fail_groq_models
        self.calls = []

    def get(self, url, **kwargs):
        if "api.groq.com" in url:
            self.calls.append(("groq", "models"))
            if self.fail_groq_models:
                raise OSError("netwerk down")
            return Response(
                200,
                {"data": [{"id": "groq-a"}, {"id": "groq-b"}]},
            )
        if "generativelanguage.googleapis.com" in url:
            self.calls.append(("gemini", "models"))
            return Response(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-2.5-flash",
                            "supportedGenerationMethods": ["generateContent"],
                        }
                    ]
                },
            )
        raise AssertionError(f"onverwachte GET {url}")

    def post(self, url, **kwargs):
        if "api.groq.com" in url:
            self.calls.append(("groq", kwargs["json"]["model"]))
            response = self.groq_responses.pop(0) if self.groq_responses else None
            return response or self._groq_ok()
        if "generativelanguage.googleapis.com" in url:
            self.calls.append(("gemini", kwargs["json"]))
            response = self.gemini_responses.pop(0) if self.gemini_responses else None
            return response or self._gemini_ok()
        raise AssertionError(f"onverwachte POST {url}")

    @staticmethod
    def _groq_ok(text="groq-ok"):
        return Response(200, {"choices": [{"message": {"content": text}}]})

    @staticmethod
    def _gemini_ok(text="gemini-ok"):
        return Response(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


def daily_groq():
    return Response(429, {"error": {"message": "daily limit reached"}})


def daily_gemini():
    return Response(
        429,
        {
            "error": {
                "message": "You exceeded your current quota",
                "details": [
                    {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}
                ],
            }
        },
    )


def make_config(groq_models=("groq-a",), gemini_models=("gemini-2.5-flash",)):
    return replace(
        BASE,
        providers=(
            replace(GROQ, search_models=groq_models, text_models=groq_models),
            replace(GEMINI, search_models=gemini_models, text_models=gemini_models),
        ),
    )


def make_client(config, session):
    return FallbackClient(
        config,
        [
            GroqProvider("gsk_test", config.providers[0], config.settings, session),
            GeminiProvider("AIza_test", config.providers[1], config.settings, session),
        ],
    )


def test_groq_exhaustion_switches_to_gemini_and_skips_rest_of_run():
    config = make_config()
    session = RoutingSession(
        groq_responses=[daily_groq()],
        gemini_responses=[
            Response(200, {"candidates": [{"content": {"parts": [{"text": "van-gemini"}]}}]})
        ],
    )
    client = make_client(config, session)
    client.available_models()
    messages = [{"role": "user", "content": "x"}]
    text, model = client.chat_with_fallback(messages, kind="search", web_search=True, max_tokens=100)
    assert (text, model) == ("van-gemini", "gemini-2.5-flash")
    assert ("groq", "search") in client.skipped
    groq_posts = [c for c in session.calls if c[0] == "groq" and c[1] != "models"]
    assert len(groq_posts) == 1

    text, model = client.chat_with_fallback(messages, kind="search", web_search=True, max_tokens=100)
    assert (text, model) == ("gemini-ok", "gemini-2.5-flash")
    groq_posts = [c for c in session.calls if c[0] == "groq" and c[1] != "models"]
    assert len(groq_posts) == 1


def test_groq_tries_next_model_before_next_provider():
    config = make_config(groq_models=("groq-a", "groq-b"))
    session = RoutingSession(
        groq_responses=[
            daily_groq(),
            Response(200, {"choices": [{"message": {"content": "groq-b-ok"}}]}),
        ]
    )
    client = make_client(config, session)
    client.available_models()
    text, model = client.chat_with_fallback(
        [{"role": "user", "content": "x"}], kind="search", web_search=True, max_tokens=100
    )
    assert (text, model) == ("groq-b-ok", "groq-b")
    assert [c for c in session.calls if c[0] == "gemini"] == [("gemini", "models")]


def test_all_providers_exhausted_raises():
    config = make_config()
    session = RoutingSession(groq_responses=[daily_groq()], gemini_responses=[daily_gemini()])
    client = make_client(config, session)
    client.available_models()
    with pytest.raises(AllModelsUnavailable):
        client.chat_with_fallback(
            [{"role": "user", "content": "x"}], kind="search", web_search=True, max_tokens=100
        )
    assert client.skipped == {("groq", "search"), ("gemini", "search")}


def test_missing_groq_key_skips_only_that_provider(capsys):
    config = make_config()
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config, session=session, environ={"GEMINI_API_KEY": "AIza_test"}
    )
    assert [p.name for p in client.providers] == ["gemini"]
    output = capsys.readouterr().out
    assert "GROQ_API_KEY" in output
    assert "gsk_test" not in output
    text, model = client.chat_with_fallback(
        [{"role": "user", "content": "x"}], kind="search", web_search=True, max_tokens=100
    )
    assert (text, model) == ("gemini-ok", "gemini-2.5-flash")


def test_missing_gemini_key_skips_only_that_provider():
    config = make_config()
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config, session=session, environ={"GROQ_API_KEY": "gsk_test"}
    )
    assert [p.name for p in client.providers] == ["groq"]


def test_disabled_provider_is_not_built():
    config = replace(
        BASE,
        providers=(GROQ, replace(GEMINI, enabled=False)),
    )
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config,
        session=session,
        environ={"GROQ_API_KEY": "gsk_test", "GEMINI_API_KEY": "AIza_test"},
    )
    assert [p.name for p in client.providers] == ["groq"]


def test_both_keys_missing_names_both_variables():
    config = make_config()
    with pytest.raises(ProviderError) as excinfo:
        FallbackClient.from_environment(config, session=RoutingSession(), environ={})
    message = str(excinfo.value)
    assert "GROQ_API_KEY" in message
    assert "GEMINI_API_KEY" in message
    assert "gsk_test" not in message
    assert "AIza_test" not in message


def test_failing_model_list_does_not_block_other_provider(capsys):
    config = make_config()
    session = RoutingSession(fail_groq_models=True)
    client = make_client(config, session)
    results = client.available_models()
    assert results["groq"] is None
    assert results["gemini"] == {"gemini-2.5-flash"}
    assert "Groq-modellijst niet opvraagbaar" in capsys.readouterr().out
    text, model = client.chat_with_fallback(
        [{"role": "user", "content": "x"}], kind="search", web_search=True, max_tokens=100
    )
    assert (text, model) == ("groq-ok", "groq-a")


def test_unknown_model_skipped_with_warning(capsys):
    config = make_config(groq_models=("onbekend",))
    session = RoutingSession()
    client = make_client(config, session)
    client.available_models()
    text, model = client.chat_with_fallback(
        [{"role": "user", "content": "x"}], kind="search", web_search=True, max_tokens=100
    )
    assert (text, model) == ("gemini-ok", "gemini-2.5-flash")
    assert "onbekend" in capsys.readouterr().out
