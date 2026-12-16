import json
from dataclasses import replace

import pytest

from agent.config import load_config
from agent.providers import ModelExhausted, ProviderError, TavilyProvider

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "config.json")
TAVILY = BASE.providers[1]


class Response:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class Session:
    def __init__(self, responses=None, fail_post=False):
        self.responses = list(responses or [])
        self.fail_post = fail_post
        self.post_calls = []

    def get(self, url, **kwargs):
        raise AssertionError(f"onverwachte GET {url}")

    def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))
        if self.fail_post:
            raise OSError("netwerk down")
        if self.responses:
            return self.responses.pop(0)
        return Response(
            200,
            {
                "results": [
                    {
                        "title": "Senior Python Engineer",
                        "url": "https://indeed.com/job/1",
                        "content": "Python en SQL in een remote team.",
                    }
                ]
            },
        )


def make_provider(models=("basic",), settings=BASE.settings, session=None):
    provider_config = replace(TAVILY, search_models=tuple(models), text_models=())
    return TavilyProvider("tvly_test", provider_config, settings, session)


def test_missing_key_names_variable_without_value():
    with pytest.raises(ProviderError, match="TAVILY_API_KEY"):
        TavilyProvider("", TAVILY, BASE.settings)


def test_tavily_has_no_model_list_and_is_search_only():
    provider = make_provider()
    assert provider.available_models() is None
    assert provider.models_for("search") == ["basic"]
    assert provider.models_for("text") == []
    with pytest.raises(ProviderError, match="alleen zoekopdrachten"):
        provider.chat("basic", [{"role": "user", "content": "x"}], web_search=False, max_tokens=100)


def test_search_uses_bearer_key_header_and_returns_jobs_json():
    session = Session()
    provider = make_provider(session=session)
    result = provider.search(
        "basic",
        "site:indeed.com Python developer",
        [{"role": "user", "content": "x"}],
        domains=("indeed.com",),
        max_tokens=1000,
    )
    url, kwargs = session.post_calls[0]
    assert url == "https://api.tavily.com/search"
    assert kwargs["headers"]["Authorization"] == "Bearer tvly_test"
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert "tvly_test" not in url
    body = kwargs["json"]
    assert body["query"] == "site:indeed.com Python developer"
    assert body["search_depth"] == "basic"
    assert body["max_results"] == 10
    assert body["include_answer"] is False
    assert body["include_domains"] == ["indeed.com"]
    payload = json.loads(result)
    assert payload["jobs"][0]["title"] == "Senior Python Engineer"
    assert payload["jobs"][0]["url"] == "https://indeed.com/job/1"
    assert payload["jobs"][0]["summary"] == "Python en SQL in een remote team."


def test_domain_filter_uses_host_part_of_domain_path():
    session = Session()
    provider = make_provider(session=session)
    provider.search(
        "basic",
        "site:linkedin.com/jobs Python developer",
        [],
        domains=("linkedin.com/jobs",),
        max_tokens=100,
    )
    assert session.post_calls[0][1]["json"]["include_domains"] == ["linkedin.com"]


def test_plan_limit_marks_exhausted_without_wait(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.tavily.time.sleep", lambda seconds: waits.append(seconds))
    session = Session([Response(432, {"detail": {"error": "plan limit exceeded"}})])
    provider = make_provider(session=session)
    with pytest.raises(ModelExhausted):
        provider.search("basic", "q", [], max_tokens=100)
    assert waits == []
    assert "basic" in provider.exhausted


def test_temporary_rate_limit_uses_retry_after(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.tavily.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        [
            Response(429, {"detail": {"error": "rate limit"}}, {"Retry-After": "2"}),
            Response(
                200,
                {
                    "results": [
                        {
                            "title": "Python Engineer",
                            "url": "https://vdab.be/job/1",
                            "content": "Python",
                        }
                    ]
                },
            ),
        ]
    )
    provider = make_provider(session=session)
    result = provider.search("basic", "q", [], max_tokens=100)
    assert waits == [2]
    assert json.loads(result)["jobs"][0]["url"] == "https://vdab.be/job/1"
    assert "basic" not in provider.exhausted


def test_http_error_does_not_leak_key():
    session = Session([Response(401, {"detail": {"error": "tvly_test ongeldig"}})])
    provider = make_provider(session=session)
    with pytest.raises(ProviderError) as excinfo:
        provider.search("basic", "q", [], max_tokens=100)
    message = str(excinfo.value)
    assert "401" in message
    assert "tvly_test" not in message


def test_network_error_does_not_leak_key():
    session = Session(fail_post=True)
    provider = make_provider(session=session)
    with pytest.raises(ProviderError) as excinfo:
        provider.search("basic", "q", [], max_tokens=100)
    assert "tvly_test" not in str(excinfo.value)
