import json
from dataclasses import replace

import pytest

from agent.client import FallbackClient
from agent.config import load_config
from agent.providers import (
    AllModelsUnavailable,
    GeminiProvider,
    GroqProvider,
    ProviderError,
    TavilyProvider,
)

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "config.json")
GROQ, TAVILY, GEMINI = BASE.providers


class Response:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class RoutingSession:
    def __init__(
        self,
        groq_responses=None,
        tavily_responses=None,
        gemini_responses=None,
        fail_groq_models=False,
    ):
        self.groq_responses = list(groq_responses or [])
        self.tavily_responses = list(tavily_responses or [])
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
                            "name": "models/gemini-a",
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
        if "api.tavily.com" in url:
            self.calls.append(("tavily", "search"))
            response = self.tavily_responses.pop(0) if self.tavily_responses else None
            return response or self._tavily_ok()
        if "generativelanguage.googleapis.com" in url:
            self.calls.append(("gemini", kwargs["json"]))
            response = self.gemini_responses.pop(0) if self.gemini_responses else None
            return response or self._gemini_ok()
        raise AssertionError(f"onverwachte POST {url}")

    @staticmethod
    def _groq_ok(text="groq-ok"):
        return Response(200, {"choices": [{"message": {"content": text}}]})

    @staticmethod
    def _tavily_ok():
        return Response(
            200,
            {
                "results": [
                    {
                        "title": "Tavily Python Engineer",
                        "url": "https://indeed.com/job/tavily-1",
                        "content": "Python en SQL",
                    }
                ]
            },
        )

    @staticmethod
    def _gemini_ok(text="gemini-ok"):
        return Response(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


def daily_groq():
    return Response(429, {"error": {"message": "daily limit reached"}})


def daily_tavily():
    return Response(432, {"detail": {"error": "plan limit exceeded"}})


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


def make_config(
    groq_models=("groq-a",),
    tavily_models=("basic",),
    gemini_search_models=(),
    gemini_text_models=("gemini-a",),
):
    return replace(
        BASE,
        providers=(
            replace(GROQ, search_models=groq_models, text_models=groq_models),
            replace(TAVILY, search_models=tavily_models, text_models=()),
            replace(GEMINI, search_models=gemini_search_models, text_models=gemini_text_models),
        ),
    )


def make_client(config, session):
    return FallbackClient(
        config,
        [
            GroqProvider("gsk_test", config.providers[0], config.settings, session),
            TavilyProvider("tvly_test", config.providers[1], config.settings, session),
            GeminiProvider("AIza_test", config.providers[2], config.settings, session),
        ],
    )


def test_groq_search_exhaustion_switches_to_tavily_and_skips_groq_rest_of_run():
    config = make_config()
    session = RoutingSession(groq_responses=[daily_groq()])
    client = make_client(config, session)
    client.available_models()
    messages = [{"role": "user", "content": "x"}]
    text, model = client.search_with_fallback(
        messages, query="site:indeed.com Python", domains=("indeed.com",), max_tokens=100
    )
    assert model == "basic"
    assert json.loads(text)["jobs"][0]["url"] == "https://indeed.com/job/tavily-1"
    assert ("groq", "search") in client.skipped
    groq_posts = [c for c in session.calls if c[0] == "groq" and c[1] != "models"]
    assert len(groq_posts) == 1

    text, model = client.search_with_fallback(messages, query="q", max_tokens=100)
    assert model == "basic"
    groq_posts = [c for c in session.calls if c[0] == "groq" and c[1] != "models"]
    assert len(groq_posts) == 1
    assert len([c for c in session.calls if c == ("tavily", "search")]) == 2


def test_groq_search_tries_next_model_before_tavily():
    config = make_config(groq_models=("groq-a", "groq-b"))
    session = RoutingSession(
        groq_responses=[
            daily_groq(),
            Response(200, {"choices": [{"message": {"content": "groq-b-ok"}}]}),
        ]
    )
    client = make_client(config, session)
    client.available_models()
    text, model = client.search_with_fallback(
        [{"role": "user", "content": "x"}], query="q", max_tokens=100
    )
    assert (text, model) == ("groq-b-ok", "groq-b")
    assert ("tavily", "search") not in session.calls
    assert [c for c in session.calls if c[0] == "gemini"] == [("gemini", "models")]


def test_groq_text_exhaustion_skips_tavily_and_switches_to_gemini():
    config = make_config()
    session = RoutingSession(groq_responses=[daily_groq()])
    client = make_client(config, session)
    client.available_models()
    text, model = client.chat_with_fallback(
        [{"role": "user", "content": "x"}], kind="text", web_search=False, max_tokens=100
    )
    assert (text, model) == ("gemini-ok", "gemini-a")
    assert ("groq", "text") in client.skipped
    assert ("tavily", "text") in client.skipped
    assert ("tavily", "search") not in session.calls


def test_all_search_providers_exhausted_raises():
    config = make_config(gemini_search_models=("gemini-a",))
    session = RoutingSession(
        groq_responses=[daily_groq()],
        tavily_responses=[daily_tavily()],
        gemini_responses=[daily_gemini()],
    )
    client = make_client(config, session)
    client.available_models()
    with pytest.raises(AllModelsUnavailable):
        client.search_with_fallback(
            [{"role": "user", "content": "x"}], query="q", max_tokens=100
        )
    assert client.skipped == {
        ("groq", "search"),
        ("tavily", "search"),
        ("gemini", "search"),
    }


def test_all_text_providers_exhausted_raises():
    config = make_config()
    session = RoutingSession(
        groq_responses=[daily_groq()],
        gemini_responses=[daily_gemini()],
    )
    client = make_client(config, session)
    client.available_models()
    with pytest.raises(AllModelsUnavailable):
        client.chat_with_fallback(
            [{"role": "user", "content": "x"}], kind="text", web_search=False, max_tokens=100
        )
    assert client.skipped == {("groq", "text"), ("tavily", "text"), ("gemini", "text")}


def test_missing_groq_key_skips_only_that_provider(capsys):
    config = make_config()
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config,
        session=session,
        environ={"GEMINI_API_KEY": "AIza_test", "TAVILY_API_KEY": "tvly_test"},
    )
    assert [p.name for p in client.providers] == ["tavily", "gemini"]
    output = capsys.readouterr().out
    assert "GROQ_API_KEY" in output
    assert "gsk_test" not in output
    text, model = client.search_with_fallback(
        [{"role": "user", "content": "x"}], query="q", max_tokens=100
    )
    assert model == "basic"
    assert "Tavily Python Engineer" in text
    text, model = client.chat_with_fallback(
        [{"role": "user", "content": "x"}], kind="text", max_tokens=100
    )
    assert (text, model) == ("gemini-ok", "gemini-a")


def test_missing_gemini_key_skips_only_that_provider(capsys):
    config = make_config()
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config,
        session=session,
        environ={"GROQ_API_KEY": "gsk_test", "TAVILY_API_KEY": "tvly_test"},
    )
    assert [p.name for p in client.providers] == ["groq", "tavily"]
    assert "GEMINI_API_KEY" in capsys.readouterr().out


def test_missing_tavily_key_skips_only_that_provider(capsys):
    config = make_config()
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config,
        session=session,
        environ={"GROQ_API_KEY": "gsk_test", "GEMINI_API_KEY": "AIza_test"},
    )
    assert [p.name for p in client.providers] == ["groq", "gemini"]
    assert "TAVILY_API_KEY" in capsys.readouterr().out


def test_disabled_provider_is_not_built():
    config = replace(
        BASE,
        providers=(GROQ, replace(TAVILY, enabled=False), GEMINI),
    )
    session = RoutingSession()
    client = FallbackClient.from_environment(
        config,
        session=session,
        environ={
            "GROQ_API_KEY": "gsk_test",
            "TAVILY_API_KEY": "tvly_test",
            "GEMINI_API_KEY": "AIza_test",
        },
    )
    assert [p.name for p in client.providers] == ["groq", "gemini"]


def test_all_keys_missing_names_all_variables():
    config = make_config()
    with pytest.raises(ProviderError) as excinfo:
        FallbackClient.from_environment(config, session=RoutingSession(), environ={})
    message = str(excinfo.value)
    assert "GROQ_API_KEY" in message
    assert "TAVILY_API_KEY" in message
    assert "GEMINI_API_KEY" in message
    assert "gsk_test" not in message
    assert "tvly_test" not in message
    assert "AIza_test" not in message


def test_only_text_key_without_search_key_is_rejected():
    session = RoutingSession()
    with pytest.raises(ProviderError) as excinfo:
        FallbackClient.from_environment(
            BASE, session=session, environ={"GEMINI_API_KEY": "AIza_test"}
        )
    message = str(excinfo.value)
    assert "GROQ_API_KEY" in message
    assert "TAVILY_API_KEY" in message
    assert "AIza_test" not in message


def test_failing_model_list_does_not_block_other_provider(capsys):
    config = make_config()
    session = RoutingSession(fail_groq_models=True)
    client = make_client(config, session)
    results = client.available_models()
    assert results["groq"] is None
    assert results["tavily"] is None
    assert results["gemini"] == {"gemini-a"}
    assert "Groq-modellijst niet opvraagbaar" in capsys.readouterr().out
    text, model = client.search_with_fallback(
        [{"role": "user", "content": "x"}], query="q", max_tokens=100
    )
    assert (text, model) == ("groq-ok", "groq-a")


def test_unknown_model_skipped_with_warning(capsys):
    config = make_config(groq_models=("onbekend",))
    session = RoutingSession()
    client = make_client(config, session)
    client.available_models()
    text, model = client.search_with_fallback(
        [{"role": "user", "content": "x"}], query="q", max_tokens=100
    )
    assert model == "basic"
    assert "Tavily Python Engineer" in text
    assert "onbekend" in capsys.readouterr().out
