from dataclasses import replace

import pytest

from agent.config import load_config
from agent.providers import GeminiProvider, ModelExhausted, ProviderError

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "config.json")
GEMINI = BASE.providers[1]


class Response:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class Session:
    def __init__(self, model_pages=None, responses=None, fail_get=False):
        self.model_pages = list(model_pages or [])
        self.responses = list(responses or [])
        self.fail_get = fail_get
        self.get_urls = []
        self.get_calls = []
        self.post_calls = []

    def get(self, url, **kwargs):
        if self.fail_get:
            raise OSError("netwerk down")
        self.get_urls.append(url)
        self.get_calls.append(kwargs)
        if self.model_pages:
            return self.model_pages.pop(0)
        return Response(200, {"models": []})

    def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))
        if self.responses:
            return self.responses.pop(0)
        return Response(
            200,
            {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]},
        )


def make_provider(
    models=("gemini-2.5-flash", "gemini-2.5-flash-lite"), settings=BASE.settings, session=None
):
    provider_config = replace(GEMINI, search_models=tuple(models), text_models=tuple(models))
    return GeminiProvider("AIza_test", provider_config, settings, session)


def ok_payload(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def temporary_quota(delay="5s", message="Resource exhausted"):
    return {
        "error": {
            "code": 429,
            "message": message,
            "status": "RESOURCE_EXHAUSTED",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.RetryInfo",
                    "retryDelay": delay,
                }
            ],
        }
    }


def daily_quota():
    return {
        "error": {
            "code": 429,
            "message": "You exceeded your current quota",
            "status": "RESOURCE_EXHAUSTED",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [
                        {
                            "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                        }
                    ],
                }
            ],
        }
    }


def test_missing_key_names_variable_without_value():
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        GeminiProvider("", GEMINI, BASE.settings)


def test_model_list_paginates_and_strips_prefix(capsys):
    pages = [
        Response(
            200,
            {
                "models": [
                    {
                        "name": "models/gemini-2.5-flash",
                        "supportedGenerationMethods": ["generateContent"],
                    },
                    {
                        "name": "models/embedding-001",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ],
                "nextPageToken": "volgende",
            },
        ),
        Response(
            200,
            {
                "models": [
                    {
                        "name": "models/gemini-2.5-flash-lite",
                        "supportedGenerationMethods": ["generateContent"],
                    }
                ]
            },
        ),
    ]
    session = Session(model_pages=pages)
    client = make_provider(session=session)
    models = client.available_models()
    assert models == {"gemini-2.5-flash", "gemini-2.5-flash-lite"}
    assert "embedding-001" not in models
    assert len(session.get_urls) == 2
    assert session.get_calls[0]["headers"]["x-goog-api-key"] == "AIza_test"
    assert session.get_calls[1]["params"]["pageToken"] == "volgende"
    assert all("AIza_test" not in url for url in session.get_urls)
    assert capsys.readouterr().out == ""


def test_unavailable_model_list_uses_config(capsys):
    session = Session(fail_get=True)
    client = make_provider(session=session)
    assert client.available_models() is None
    assert "niet opvraagbaar" in capsys.readouterr().out
    assert client.models_for("search") == ["gemini-2.5-flash", "gemini-2.5-flash-lite"]


def test_search_call_uses_google_search_and_key_header():
    session = Session(responses=[Response(200, ok_payload("resultaat"))])
    client = make_provider(session=session)
    text = client.chat(
        "gemini-2.5-flash",
        [
            {"role": "system", "content": "systeem"},
            {"role": "user", "content": "zoek"},
            {"role": "assistant", "content": "eerder"},
            {"role": "user", "content": "nog eens"},
        ],
        web_search=True,
        max_tokens=250,
    )
    assert text == "resultaat"
    url, kwargs = session.post_calls[0]
    assert url.endswith("/models/gemini-2.5-flash:generateContent")
    assert "AIza_test" not in url
    assert kwargs["headers"]["x-goog-api-key"] == "AIza_test"
    body = kwargs["json"]
    assert body["tools"] == [{"google_search": {}}]
    assert body["generationConfig"]["maxOutputTokens"] == 250
    assert body["systemInstruction"]["parts"][0]["text"] == "systeem"
    assert [item["role"] for item in body["contents"]] == ["user", "model", "user"]


def test_scoring_call_has_no_tools_and_skips_thought_parts():
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "intern redeneren", "thought": True},
                        {"text": '{"score": 80'},
                        {"text": '}'},
                    ]
                }
            }
        ]
    }
    session = Session(responses=[Response(200, payload)])
    client = make_provider(session=session)
    text = client.chat(
        "gemini-2.5-flash",
        [{"role": "user", "content": "score"}],
        web_search=False,
        max_tokens=100,
    )
    assert text == '{"score": 80}'
    body = session.post_calls[0][1]["json"]
    assert "tools" not in body


def test_daily_quota_is_exhausted_without_wait(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.gemini.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(responses=[Response(429, daily_quota())])
    client = make_provider(models=("gemini-2.5-flash",), session=session)
    with pytest.raises(ModelExhausted):
        client.chat(
            "gemini-2.5-flash",
            [{"role": "user", "content": "x"}],
            web_search=False,
            max_tokens=100,
        )
    assert waits == []
    assert "gemini-2.5-flash" in client.exhausted


def test_temporary_quota_uses_retry_info_delay(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.gemini.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        responses=[
            Response(429, temporary_quota("5s")),
            Response(200, ok_payload("ok")),
        ]
    )
    client = make_provider(session=session)
    text = client.chat(
        "gemini-2.5-flash",
        [{"role": "user", "content": "x"}],
        web_search=False,
        max_tokens=100,
    )
    assert text == "ok"
    assert waits == [5]
    assert "gemini-2.5-flash" not in client.exhausted


def test_temporary_quota_uses_retry_after_header(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.gemini.time.sleep", lambda seconds: waits.append(seconds))
    session = Session(
        responses=[
            Response(429, temporary_quota(), {"Retry-After": "2"}),
            Response(200, ok_payload("ok")),
        ]
    )
    client = make_provider(session=session)
    client.chat(
        "gemini-2.5-flash",
        [{"role": "user", "content": "x"}],
        web_search=False,
        max_tokens=100,
    )
    assert waits == [2]


def test_temporary_quota_wait_is_capped(monkeypatch):
    waits = []
    monkeypatch.setattr("agent.providers.gemini.time.sleep", lambda seconds: waits.append(seconds))
    settings = replace(BASE.settings, max_retry_wait_seconds=3)
    session = Session(
        responses=[
            Response(429, temporary_quota("300s")),
            Response(200, ok_payload("ok")),
        ]
    )
    client = make_provider(settings=settings, session=session)
    client.chat(
        "gemini-2.5-flash",
        [{"role": "user", "content": "x"}],
        web_search=False,
        max_tokens=100,
    )
    assert waits == [3]


def test_http_error_names_model_and_status_without_key():
    session = Session(responses=[Response(403, {"error": {"message": "AIza_test verboden"}})])
    client = make_provider(session=session)
    with pytest.raises(ProviderError) as excinfo:
        client.chat(
            "gemini-2.5-flash",
            [{"role": "user", "content": "x"}],
            web_search=False,
            max_tokens=100,
        )
    message = str(excinfo.value)
    assert "403" in message
    assert "AIza_test" not in message
