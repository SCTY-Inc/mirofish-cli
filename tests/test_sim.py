"""Who knows what, what can happen, and rewinding. No models involved."""

import json
import re

import pytest

from mirofish import engine, prompts, render, sim, store


def player(pid, name, mover=False, hears=False):
    traits = dict.fromkeys(("wants", "fears", "can_do", "cannot", "can_see"), "x")
    return {"id": pid, "name": name, **traits, "secret": f"secret of {pid}", "is_mover": mover, "hears_at_start": hears}


def move(number, pid, kind="act", what="did a thing"):
    return {"id": f"M{number}.{pid}", "player": pid, "kind": kind, "what": what, "tell": [], "why": f"why {pid}", "remember": "note"}


def event(eid, what, seen_by, causes=("X0.1",)):
    return {"id": eid, "what": what, "causes": list(causes), "seen_by": seen_by}


@pytest.fixture
def run():
    people = [player("P1", "Clinic", mover=True), player("P2", "Nurse at night", hears=True), player("P3", "City council")]
    base = {
        "move": "open a clinic", "want": "short waits", "horizon": "1 year", "rounds": 2, "calendar": ["May", "June"], "players": people,
        "evidence": [
            {"id": "E1", "claim": "public fact", "kind": "fact", "date": "unknown", "checked": "source found, wording not checked"},
            {"id": "E2", "claim": "private memo", "kind": "fact", "date": "unknown", "checked": "quote found in file"},
        ],
    }
    base["sim"] = {
        "opening": sim.opening(base),
        "rounds": [
            {"number": 1, "when": "May", "world": "w", "moves": [move(1, "P1"), move(1, "P2", "leave"), move(1, "P3", "wait")],
             "events": [event("X1.1", "whispered", ["P1"]), event("X1.2", "headline", ["everyone"])]},
            {"number": 2, "when": "June", "world": "w", "moves": [move(2, "P1")], "events": [event("X2.1", "later", [])]},
        ],
        "story": {"story": "s </script><b>", "turning_point": "t", "turning_point_event": "X1.2", "surprise": "Nothing"},
    }
    return base


def test_only_those_told_know_about_the_move(run):
    assert run["sim"]["opening"]["seen_by"] == ["P1", "P2"]
    assert "open a clinic" not in json.dumps(sim.view("P3", run["sim"]))


def test_a_player_sees_only_what_reached_them(run):
    council, clinic = json.dumps(sim.view("P3", run["sim"])), json.dumps(sim.view("P1", run["sim"]))
    assert "headline" in council and "whispered" not in council and "why P1" not in council
    assert "whispered" in clinic and "why P1" in clinic and "why P2" not in clinic


def test_prompt_keeps_secrets_goal_and_private_files_from_others(run):
    nurse, clinic = run["players"][1], run["players"][0]
    theirs = prompts.turn(run, nurse, sim.view("P2", run["sim"]), "May")
    ours = prompts.turn(run, clinic, sim.view("P1", run["sim"]), "May")
    assert "secret of P2" in theirs and "secret of P1" not in theirs
    assert "private memo" not in theirs and "short waits" not in theirs and "public fact" in theirs
    assert "private memo" in ours and "short waits" in ours


def test_referee_never_sees_private_reasons_or_secrets(run):
    text = prompts.referee(run, sim.rewind(run["sim"], 2), run["sim"]["rounds"][1])
    assert "why P" not in text and "secret of" not in text


def test_events_need_a_real_cause_and_real_witnesses():
    names = {"P1": "a", "P2": "b"}
    raw = [
        {"what": "ok", "causes": ["M1.P1", "ghost"], "seen_by": ["P2", "P9"]},
        {"what": "meteor", "causes": ["ghost"], "seen_by": ["everyone"]},
        {"what": "public", "causes": ["X0.1"], "seen_by": ["P1", "everyone"]},
    ]
    kept, dropped = sim.settle_events(raw, 1, {"X0.1"}, [move(1, "P1")], names)
    assert dropped == 1
    assert [(e["id"], e["causes"], e["seen_by"]) for e in kept] == [("X1.1", ["M1.P1"], ["P2"]), ("X1.2", ["X0.1"], ["everyone"])]


def test_someone_who_leaves_takes_no_more_turns(run):
    assert [p["id"] for p in sim.still_in(run["players"], run["sim"])] == ["P1", "P3"]


def test_find_player(run):
    assert sim.find(run["players"], "p2")[0]["name"] == "Nurse at night"
    assert sim.find(run["players"], "council")[0]["id"] == "P3"
    assert len(sim.find(run["players"], "all")) == 3
    for vague in ("c", "nobody"):
        with pytest.raises(ValueError, match="Choose one"):
            sim.find(run["players"], vague)


def test_inject_rewinds_and_leaves_the_original_alone(run, tmp_path, monkeypatch):
    monkeypatch.setenv("MIROFISH_HOME", str(tmp_path))
    run |= {
        "id": "parent-1", "status": "done", "files": [], "offline": True, "models": "claude", "unknowns": [], "back": {}, "options": [],
        "effects": [{"id": "1.1", "order": 1}, {"id": "2.1", "order": 2}],
    }
    child = engine.inject(run, "a strike", 2)
    assert [r["number"] for r in child["sim"]["rounds"]] == [1] and len(run["sim"]["rounds"]) == 2
    assert "story" not in child["sim"]
    assert child["injected"] == [{"round": 2, "what": "a strike"}] and child["parent"] == "parent-1"
    assert [e["id"] for e in child["effects"]] == ["1.1"]
    assert "June: a strike" in prompts.situation(child)
    assert store.load(child["id"])["difference"] == "June: a strike"
    for bad in (0, 3):
        with pytest.raises(ValueError, match="round must be"):
            engine.inject(run, "x", bad)


def test_model_text_cannot_break_out_of_the_replay_page(run):
    page = render.replay_page(run)
    assert "</script><b>" not in page and "__DATA__" not in page
    data = re.search(r'id="data">(.*?)</script>', page, re.DOTALL).group(1)
    assert json.loads(data)["story"] == "s </script><b>"


def test_brief_says_what_only_the_rehearsal_found(run):
    run |= {"id": "r", "effects": [{"id": "2.1", "raised_by": ["rehearsal"]}, {"id": "2.2", "raised_by": ["money", "rehearsal"]}]}
    assert "only the rehearsal found: 2.1." in render.rehearsal(run)


def test_timeline_marks_quiet_players_and_unseen_events(run):
    text = render.timeline(run)
    assert "Doing nothing:* City council" in text and "nobody notices" in text
