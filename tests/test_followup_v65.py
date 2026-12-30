import json
from dataclasses import replace
import pytest

from scripts import continuation_v65 as c
from scripts import peer_pilot_v65 as p
from scripts.run_disclosure_v65 import CFG, play
from mafia_lab.engine import Role
from mafia_lab.policies import teammates


def test_no_redundant_living_report_and_route():
    for i in (2, 5):
        seed = CFG["smoke"] + i
        fast = c.one(seed)
        assert fast == c.one(seed, full=True)
        for h in c.HUNTERS:
            original = play("448", seed, "legacy", h)
            base = fast["data"][h + "-legacy-repeat"]
            assert (base["win"], base["claims"], base["hunts"]) == (
                original["win"],
                original["claims"],
                original["hunts"],
            )
            gate = c.play(seed, h, "clear_last", True)
            ref = fast["data"][
                h + ("-day2-stop" if fast["first"]["hit"] else "-last-stop")
            ]
            assert all(gate[k] == v for k, v in ref.items())
            for k, v in fast["data"].items():
                if k.endswith("stop"):
                    days = {
                        d
                        for d, slot, *_ in v["claims"]
                        if d >= 2 and slot == "last_words"
                    }
                    assert not any(
                        d in days and s != "last_words" for d, s, *_ in v["claims"]
                    )


def test_peer_api_projection_and_parse_offline():
    seed, obs, base = p.select()
    team = sorted(teammates(obs))
    views = [json.loads(p.message(obs, i).split("\n")[1]) for i in team]
    for i, data in zip(team, views):
        assert set(data) == {"you", "mafia", "alive", "speech", "votes"}
        assert data["you"] == i and data["mafia"] == team
        assert {**data, "you": team[0]} == views[0]
        for m in data["speech"]:
            assert set(m) == {
                "speaker",
                "kind",
                "target",
                "verdict",
                "context",
                "day",
                "targets",
            }
    t = base["target"]
    assert p.parse(json.dumps([t] * 4), obs) == [t] * 4
    for raw in [
        "x",
        None,
        "[true,true,true,true]",
        json.dumps([team[0]] * 4),
        json.dumps([t] * 3),
    ]:
        assert p.parse(raw, obs) is None
    with pytest.raises(ValueError):
        p.message(replace(obs, role=Role.CIVILIAN), team[0])
    with pytest.raises(ValueError):
        p.message(obs, t)
