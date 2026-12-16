import pytest


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    """Voorkomt echte wachttijden; tests die de wachttijd controleren patchen zelf opnieuw."""
    monkeypatch.setattr("agent.discovery.time.sleep", lambda seconds: None)
    monkeypatch.setattr("agent.providers.groq.time.sleep", lambda seconds: None)
    monkeypatch.setattr("agent.providers.gemini.time.sleep", lambda seconds: None)
    monkeypatch.setattr("agent.providers.tavily.time.sleep", lambda seconds: None)
