import json

import pytest

from agent.config import ConfigError, load_config

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def test_load_valid_config():
    config = load_config(ROOT / "config.json")
    assert len(config.platforms) == 4
    assert [p.name for p in config.platforms] == ["Indeed", "LinkedIn", "VDAB", "Glassdoor"]
    assert len(config.settings.slots) == 4
    assert config.settings.score_threshold == 60
    assert [p.name for p in config.providers] == ["groq", "gemini"]
    assert config.providers[0].search_models[0].startswith("openai/gpt-oss")
    assert config.providers[1].key_env == "GEMINI_API_KEY"


def test_missing_config_names_file(tmp_path):
    with pytest.raises(ConfigError, match="ontbreekt"):
        load_config(tmp_path / "config.json")


def test_invalid_threshold_names_field(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["settings"]["score_threshold"] = 150
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="score_threshold"):
        load_config(path)


def test_negative_retry_setting_names_field(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["settings"]["max_retries"] = -1
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="max_retries"):
        load_config(path)


def test_disabled_platform_is_kept(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["platforms"][0]["enabled"] = False
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    config = load_config(path)
    assert config.platforms[0].enabled is False


def test_duplicate_slot_ids_are_rejected(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["settings"]["slots"][1]["id"] = 0
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="dubbel"):
        load_config(path)


def test_missing_providers_is_rejected(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data.pop("providers")
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="providers"):
        load_config(path)


def test_unknown_provider_name_is_rejected(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["providers"][0]["name"] = "openrouter"
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="openrouter|groq"):
        load_config(path)


def test_missing_provider_models_field_is_rejected(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["providers"][0].pop("search_models")
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="search_models"):
        load_config(path)


def test_duplicate_provider_name_is_rejected(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["providers"][1]["name"] = "groq"
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="dubbel"):
        load_config(path)


def test_disabled_and_duplicate_unknown_provider_order_is_preserved(tmp_path):
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data["providers"] = list(reversed(data["providers"]))
    data["providers"][0]["enabled"] = False
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    config = load_config(path)
    assert [p.name for p in config.providers] == ["gemini", "groq"]
    assert config.providers[0].enabled is False
