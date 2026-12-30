"""V63 compatibility with archived workshop actions and legal-knowledge checks."""

from dataclasses import replace
import importlib
from pathlib import Path
from random import Random
import sys

import pytest

from mafia_lab.coordination_v63 import (
    cover,
    fallback_pool,
    pass_pool,
    reveal_kill,
    reveal_vote,
)
from mafia_lab.engine import Message, PublicEvent, Role, from_roles, observe
from scripts.run_coordination_v63 import CFG, GOOD, MAFIA, basic, one, rules, run_game

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    workshop = importlib.import_module("run_selective_v60")
finally:
    sys.path.pop(0)


def test_unchanged_config_and_v60_traces():
    spec, q = workshop.prior.setup(workshop.load(workshop.CONFIG))
    assert spec == (
        rules("448"),
        GOOD,
        ("late_copy", MAFIA, CFG["cooperation"], CFG["relay"]),
    )
    assert q == CFG["q"]
    for night, opponent, seed in (
        ("position", "combined", 256000006),
        ("position", "combined", 256000446),
        ("uniform", "ballot", 254000000),
        ("uniform", "original", 254000119),
    ):
        ref = workshop.play_selective(spec, q, seed, night, opponent)
        out, api, state = run_game(
            "448", seed, night, opponent, legacy=True, trace=True
        )
        assert out.transcript == ref["events"]
        assert out.good_win == ref["win"]
        assert api.draws == [
            (d["player"], d["draw"]) for d in ref["decisions"] if d["draw"] is not None
        ]


def test_cover_only_rewrites_nonclaims_and_does_not_use_role():
    for context in ("last_words", "day", "pk"):
        a = Message(3, "pass", context=context, day=1)
        b = replace(a, kind="civilian")
        for i in range(32):
            assert cover(a, i, 0.5) == cover(b, i, 0.5)
            assert cover(b, i, 1) == a and cover(a, i, 0) == b
        assert {cover(a, i, 0.5).kind for i in range(32)} == {"civilian", "pass"}
    for m in [
        Message(1, "report", 2, True),
        Message(2, "nominate", 1),
        Message(1, "police"),
    ]:
        assert cover(m, 3, 0.5) == m


def test_only_public_roles_and_legal_targets():
    obs = observe(
        from_roles(["civilian", "police", "mafia", "civilian", "police", "mafia"]), 0
    )
    obs = replace(
        obs,
        day=2,
        alive=(0, 2, 3, 4, 5),
        messages=(Message(1, "report", 2, True), Message(5, "report", 1, True)),
    )
    assert reveal_vote(obs, 3, None) == 3
    seen = replace(
        obs, public_events=(PublicEvent("role_reveal", 1, 1, outcome="police"),)
    )
    assert reveal_vote(seen, 3, None) == 2
    assert reveal_vote(seen, 3, (3, 5)) == 5
    assert reveal_vote(seen, 3, (3, 4)) == 3
    cleared = replace(seen, messages=(Message(1, "report", 3, False),))
    assert reveal_vote(cleared, 3, (0, 3)) is None
    assert reveal_vote(cleared, 3, (3, 4)) == 4
    private = replace(seen, messages=seen.messages + (Message(5, "report", 0, True),))
    assert reveal_vote(private, 5, None) == 5


def test_mafia_controls_are_view_local():
    a = observe(
        from_roles(["mafia", "mafia", "civilian", "police", "police", "civilian"]), 0
    )
    b = observe(
        from_roles(["mafia", "mafia", "police", "civilian", "police", "civilian"]), 1
    )
    for obs in (a, b):
        obs = replace(
            obs, day=1, messages=(Message(0, "pass", day=1), Message(2, "pass", day=1))
        )
        assert pass_pool(obs) == [2]
        assert fallback_pool(obs, (0, 1, 2, 3)) == (2, 3)
        declared = replace(
            obs, messages=obs.messages + (Message(0, "accuse", 3, day=1),)
        )
        assert fallback_pool(declared, (0, 1, 2, 3)) == ()
        record = PublicEvent("vote", 1, ballots=((5, 4),))
        dead = replace(obs, alive=(0, 1, 2, 3, 5), public_events=(record,), day=2)
        assert reveal_kill(dead, 5, Random(1)) == 5
        seen = replace(
            dead,
            public_events=(record, PublicEvent("role_reveal", 1, 4, outcome="police")),
        )
        assert reveal_kill(seen, 5, Random(1)) in (2, 3)
        assert reveal_kill(replace(seen, day=1), 5, Random(1)) == 5


@pytest.mark.parametrize("board", ["224", "336", "448"])
def test_aliases_match_full_executions(board):
    for seed in [271020000, 271020001]:
        short = one(board, seed)
        full = one(board, seed, full=True)
        expanded = {
            **short["data"],
            **{k: short["data"][v] for k, v in short["alias"].items()},
        }
        assert expanded == full["data"]
        assert len(expanded) == 41
        assert short["basic"] == full["basic"]
        for label, arm in expanded.items():
            if label.endswith(("_C", "_RC")):
                assert len({bit for p, bit in arm["draws"]}) <= 1
            if label.endswith(("_S", "_RS")):
                choices = {}
                for d, pk, p, t in arm["team"]:
                    assert choices.setdefault((d, pk), t) == t
            for votes in arm["ballots"]:
                assert all(p != target for p, target in votes)


def test_basic_regression_on_old_offline_fixtures():
    import json

    for board in ("224", "448"):
        path = Path("results/v62_views") / (board + ".jsonl")
        for row in list(map(json.loads, path.read_text().splitlines()))[:6]:
            for attack, key in ((False, "base"), (True, "response")):
                game = basic(board, row["seed"], True, attack)
                assert game["win"] == row[key]["town_win"]
                assert game["n2"] == row[key]["target"]


def test_paired_intervals_and_family():
    from scripts.analyze_coordination_v63 import effect

    same = effect([0] * 100, True)
    assert same["ci95"][0] < 0 < same["ci95"][1] and same["bonferroni"] == 1
    pos = effect([1] * 30 + [-1] * 2 + [0] * 70, True)
    neg = effect([-1] * 30 + [1] * 2 + [0] * 70, True)
    assert pos["gain"] == 30 and pos["bonferroni"] == 12 * pos["p"] < 0.05
    assert pos["ci95"] == pytest.approx([-x for x in neg["ci95"][::-1]])


def test_reveal_honors_last_words_and_cannot_override_private_bad():
    out, api, start = run_game(
        "224", 271020000, "position", "combined", reveal=True, trace=True
    )
    deaths = []
    for e in out.transcript:
        payload = e["payload"]
        if e["event"] in {"night_death", "day_death"}:
            deaths.append(payload["victim"])
        if e["event"] == "role_reveal":
            assert payload["player"] == deaths[-1]
            assert payload["outcome"] == start.roles[deaths[-1]].value
    assert any(e["event"] == "role_reveal" for e in out.transcript)
