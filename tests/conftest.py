import pytest


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    """Voorkomt echte wachttijden; tests die de wachttijd controleren patchen zelf opnieuw."""
    monkeypatch.setattr("agent.discovery.time.sleep", lambda seconds: None)
    monkeypatch.setattr("agent.groq_client.time.sleep", lambda seconds: None)
