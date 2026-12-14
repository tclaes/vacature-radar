import json
from datetime import datetime

from agent.config import load_config
from agent.discovery import collect_jobs, normalize_jobs
from agent.schedule import select_slot, slot_for_hour
from agent.state import State

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT / "config.json")
DAY = "2026-12-12"


def test_slot_for_hour():
    assert slot_for_hour(CONFIG, 9).id == 0
    assert slot_for_hour(CONFIG, 13).id == 1
    assert slot_for_hour(CONFIG, 18).id == 2
    assert slot_for_hour(CONFIG, 22).id == 3


def test_missed_slot_is_caught_up():
    state = State({})
    selection = select_slot(state, CONFIG, datetime(2026, 12, 12, 13, 0))
    assert selection.slot is not None
    assert selection.slot.id == 0
    assert "ingehaald" in selection.reason


def test_second_trigger_in_same_slot_is_skipped():
    state = State({})
    state.mark_slot(DAY, 0)
    selection = select_slot(state, CONFIG, datetime(2026, 12, 12, 10, 30), requested=0)
    assert selection.slot is None
    assert "al verwerkt" in selection.reason


def test_all_four_slots_are_registered_in_one_day():
    state = State({})
    for hour in (9, 13, 18, 22):
        selection = select_slot(state, CONFIG, datetime(2026, 12, 12, hour, 0))
        assert selection.slot is not None
        state.mark_slot(DAY, selection.slot.id)
    assert state.slots[DAY] == [0, 1, 2, 3]
    assert select_slot(state, CONFIG, datetime(2026, 12, 12, 23, 0)).slot is None


def test_state_survives_corrupt_file(tmp_path, capsys):
    path = tmp_path / "jobs.json"
    path.write_text("{ geen json", encoding="utf-8")
    state = State.load(path)
    assert state.seen == {}
    assert "kon niet worden gelezen" in capsys.readouterr().out


def test_state_roundtrip_and_pruning(tmp_path):
    path = tmp_path / "jobs.json"
    state = State.load(path)
    state.mark_slot(DAY, 0)
    state.add_jobs(
        normalize_jobs(
            {"jobs": [{"title": "Python Engineer", "url": "https://indeed.com/job/1"}]},
            "Indeed",
            datetime(2026, 12, 12).date(),
        ),
        DAY,
    )
    state.save()
    assert json.loads(path.read_text(encoding="utf-8"))["seen"]
    reloaded = State.load(path)
    assert reloaded.slot_done(DAY, 0)
    assert "indeed.com/job/1" in reloaded.seen_keys
    assert reloaded.prune(datetime(2027, 2, 1).date(), keep_days=10) == 1


class PartialFailureClient:
    def chat_with_fallback(self, messages, kind, web_search=False, max_tokens=3000):
        text = messages[-1]["content"]
        if "indeed.com" in text:
            raise RuntimeError("testfout")
        return (
            '{"jobs":[{"title":"Python Engineer","url":"https://linkedin.com/jobs/2",'
            '"summary":"Python"}]}',
            "fake",
        )


def test_one_failing_query_does_not_abort_the_run(capsys):
    from agent.discovery import build_queries
    from agent.profile import load_profile

    profile = load_profile(ROOT / "tests" / "fixtures" / "profile.json")
    queries = build_queries(CONFIG, profile, slot_id=0, today=datetime(2026, 12, 12).date())
    jobs, errors = collect_jobs(PartialFailureClient(), queries, CONFIG, datetime(2026, 12, 12).date())
    assert len(errors) == sum(1 for query in queries if query.platform == "Indeed")
    assert jobs
    assert all(job.source != "Indeed" for job in jobs)
    assert "testfout" in capsys.readouterr().out
