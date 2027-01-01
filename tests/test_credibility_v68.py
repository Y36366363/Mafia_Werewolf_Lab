import json
from pathlib import Path
from unittest.mock import patch
import pytest
from scripts import run_credibility_v68 as run
from scripts import deliberation_v68 as llm
from scripts import diagnostic_v68 as diag
from mafia_lab.credibility_v68 import assess, source, forecast, policy

EV = ({5: 7}, {(1, 2), (3, 2)})
S = run.CFG["smoke"]


def test_distinct_sources_and_contradiction():
    assert source(5, 2, *EV) == 0 and source(1, 2, *EV) == 2 and source(4, 2, *EV) == 1
    assert not assess([(1, 2), (1, 2)], 7, EV, "crowd")
    assert not assess([(1, 7), (3, 7)], 7, EV, "guard")
    votes = [(5, 2), (4, 2)]
    assert assess(votes, 7, EV, "crowd")[-1][0]
    assert assess(votes, 7, EV, "credit") is None
    assert assess(votes + [(1, 2)], 7, EV, "credit")[1:3] == [4, 1]


def test_shared_source_and_adjacent_votes():
    assert assess([(1, 2), (4, 7), (3, 2)], 7, EV, "guard") is None
    assert assess([(1, 2), (4, 7), (3, 2)], 7, EV, "credit")
    assert assess([(4, 2), (6, 2)], 7, EV, "guard") is None
    assert assess([(4, 2), (1, 7), (6, 2)], 7, EV, "guard")[0] == 2
    assert assess([(4, 2), (1, 2)], 7, EV, "guard")[0] == 2


def test_pivotal_only_with_opportunity():
    assert not forecast([(4, 2)], 6, 7, 2, [0, 1, 3], 7, EV)[0]
    assert forecast([(4, 2), (3, 7)], 6, 7, 2, [0, 1, 8], 7, EV)[0]
    assert not forecast([(4, 2), (3, 7), (1, 7), (8, 7)], 6, 7, 2, [], 7, EV)[0]


def test_feedback_and_block_selector():
    row = {
        "day": {"context": "1-0"},
        "path": {"arm": "joint", "win": 0},
        "style": "private",
        "info": {"roles": "secret"},
    }
    assert run.feedback(row) == ("1-0", "joint", 1)
    out = policy([run.feedback(row)], run.CFG)
    assert out["1-0"]["action"] == "joint"
    assert policy([], run.CFG)["1-0"]["action"] == "trail"
    with pytest.raises(ValueError):
        policy([("1-0", "joint", 1, "role")], run.CFG)


@pytest.mark.parametrize("op", ["normal", "imitate"])
def test_first_day_v67_parity(op):
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for seed in [S + 1, S + 2, S + 4]:
            for st in ("base", "crowd"):
                i, g = run.core.game(seed, op + "-" + st, None)
                info, d, x = run.game(seed, st, op)
                assert info["roles"] == i["roles"]
                assert (d["exile"], d["votes"], x["hunts"], x["win"]) == (
                    g["exile"],
                    g["ballots"],
                    g["hunts"],
                    g["win"],
                )


def test_arm_cannot_change_first_day_or_identity():
    models = [policy([("1-0", a, 1)], run.CFG) for a in run.CFG["arms"]]
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for seed in [S, S + 1, S + 3]:
            results = [run.game(seed, "pivot", "delay", m) for m in models]
            assert all(x[:2] == results[0][:2] for x in results)
            assert {x[-1]["arm"] for x in results} == set(run.CFG["arms"])


def test_diagnostic_omits_labels_and_pairs_on_same_initial():
    case = dict(
        actor=2,
        alive=[1, 2, 3],
        prefix=[[3, 1]],
        speech=[],
        alternative="B",
        seed=9,
        paths=[dict(target=1, exile=1, win=0), dict(target=3, exile=3, win=1)],
        roles="cccm",
        attack="normal",
    )
    calls = []

    def fake(index, mode, msg):
        data = json.loads(msg.split("\n")[1])
        keys = {"you", "alive", "speech", "options"}
        if mode != "initial":
            keys.add("your_initial")
            assert data["your_initial"] == "A"
        if mode == "visible":
            keys.add("earlier_votes_in_order")
        assert set(data) == keys and data["you"] == 2
        calls.append(mode)
        return "B" if mode == "visible" else "A"

    rows = llm.evaluate([case, case], fake)
    assert calls == ["initial", "private", "visible", "initial", "visible", "private"]
    assert llm.summarize(rows)["visible_vs_private"]["gain"] == 2
    assert not llm.evaluate([case], lambda *a: None)[0]["complete"]
    with pytest.raises(ValueError):
        llm.prompt(dict(case, actor=1))


def test_selection_uses_distinct_seeds_without_winner_label():
    rows = [
        dict(seed=i, attack=op, accepted=i % 2 == 0, tier=i // 4)
        for i in range(10)
        for op in run.ATTACKS
    ]
    picked = diag.select(rows)
    assert len({r["seed"] for r in picked}) == 8
    assert [r["alternative"] for r in picked] == list("ABABABAB")


def test_transfer_source_and_joint_thresholds():
    from scripts import source_transfer_v68 as tr

    prefix = [(4, 2), (1, 2)]
    pair = assess(prefix, 7, EV, "crowd")
    a, b, joint, pos = tr.keys(pair, [4, 1])
    counts = {a: [2, 0], b: [1, 1], joint: [0, 2], pos: [2, 0]}
    assert not tr.decide(counts, prefix, 7, EV, "calibrated")
    assert tr.decide(counts, prefix, 7, EV, "position") == pair
    assert not tr.decide({}, prefix, 7, EV, "position")
    counts[b] = [0, 1]
    assert not tr.decide(counts, prefix, 7, EV, "position")
    assert not tr.decide(counts, prefix + [(3, 2)], 7, EV, "position")


def test_transfer_pair_preserves_first_mafia_vote():
    from scripts import source_transfer_v68 as tr

    seed = next(s for s in range(S, S + 1000) if run.core.eligible(s))
    row = tr.task(([seed], {}, policy([], run.CFG)))[0]
    normal = row["data"]["normal-credit"]["day"]
    mafia = [p for p, _ in normal["votes"] if row["info"]["roles"][p] == "m"]
    for op in ("middle", "random"):
        force = row["data"][op + "-credit"]["day"]
        assert force["forgers"] == mafia[1:3]
        votes = dict(force["votes"])
        assert votes[mafia[0]] == dict(normal["votes"])[mafia[0]]
        assert votes[mafia[1]] == votes[mafia[2]] != normal["report"]
        assert votes[mafia[1]] not in mafia


def test_mediation_keeps_no_vote_control_on_flagged_pairs():
    from scripts.verify_credibility_v68 import mediated

    row = dict(
        seed=1,
        complete=True,
        detail={
            "private": dict(win=1, mafia_exit=True),
            "visible": dict(win=0, mafia_exit=False),
        },
    )
    case = dict(seed=1, pair=[2, 4, 6, 1, 1, [False, False, True]], accepted=False)
    assert mediated([case], [row], "credit")["loss"] == 1
    assert mediated([case], [row], "guard")["win"] == 1
    assert not mediated([case], [dict(row, complete=False)], "guard")


def test_exposure_control_uses_identical_pivot_prefix():
    from scripts import exposure_v68 as exposure

    # Exercise the same code on an out-of-sample smoke seed without selecting on wins.
    seed = next(s for s in range(S, S + 1000) if run.core.eligible(s))
    row = exposure.task([(seed, "c")])[0]
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        model = json.loads(exposure.LEARNED.read_text())
        info, day, g = run.game(seed, "guard", "normal", model)
        assert row["info"] == info and row.get("guard", row["pivot"]) == day
        assert row["history"][-1] == g
