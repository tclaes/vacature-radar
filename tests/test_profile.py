import json

import pytest

from agent.profile import ProfileError, load_profile

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
PROFILE = ROOT / "tests" / "fixtures" / "profile.json"


def test_valid_profile_loads():
    profile = load_profile(PROFILE)
    assert profile.roles
    assert profile.searches
    assert "Python" in profile.core_skills


def test_missing_profile_names_file(tmp_path):
    with pytest.raises(ProfileError, match="ontbreekt"):
        load_profile(tmp_path / "profile.json")


def test_email_is_rejected(tmp_path):
    data = json.loads(PROFILE.read_text(encoding="utf-8"))
    data["email"] = "iemand@example.com"
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProfileError, match="email"):
        load_profile(path)


def test_empty_roles_are_rejected(tmp_path):
    data = json.loads(PROFILE.read_text(encoding="utf-8"))
    data["roles"] = []
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProfileError, match="roles"):
        load_profile(path)
