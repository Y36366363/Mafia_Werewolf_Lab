from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import json
import pytest

from mafia_lab.partial_v67 import retain, candidates, predict
from mafia_lab.engine import Role
from scripts import run_partial_v67 as run
from scripts import peers_v67 as peer
from scripts import coalition_v67 as coalition
from scripts import second_vote_v67 as second
from scripts import confirm_adaptation_v66 as v66

S = run.CFG["smoke"]
sim = run.sim


@pytest.fixture
def fast():
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        yield


def test_coupled_keep_and_vote_gates():
    for seed in range(S, S + 100):

        def f(mode, prefix=(2, 2, 3), left=1, target=3):
            return retain(mode, run.CFG["keep"], seed, 1, target, 3, prefix, left)

        assert not f("full") and f("private")
        assert f("quarter") <= f("half")
        assert f("support") and not f("support", (2, 2))
        assert f("reach") and not f("reach", (2, 2, 2, 3))
        assert f("hit") and not f("hit", target=2)


def test_prediction_uses_legal_observations_only():
    with pytest.raises(ValueError):
        candidates(SimpleNamespace(role=Role.POLICE), {})
    with pytest.raises(ValueError):
        candidates(SimpleNamespace(role=Role.MAFIA, investigations=(1,)), {})
    tree = [
        [0, 1.5, 1, 2, 0.4, 100],
        [-2, -2, -1, -1, 0.2, 50],
        [-2, -2, -1, -1, 0.6, 50],
    ]
    assert predict(tree, {9: [1], 6: [2], 1: [2]}) == 6


@pytest.mark.parametrize("offset", [0, 1, 8])
def test_full_disguise_parity(offset, fast):
    seed = S + offset
    timing = "day2" if run.play(seed, "full", "trail", None)[0]["hit"] else "last"
    with patch.object(sim, "Trial", v66.mask.Disguise):
        info, x, _ = sim.play(seed, timing, 10, "trail")
    i, d, g, _ = run.play(seed, "full", "trail", None)
    assert info["roles"] == i["roles"]
    assert x["d1"] == [t for p, t in d["ballots"]]
    assert x["win"] == g["win"] and x["exit"] == d["exit"]
    assert [a[2] for a in x["hunts"]] == [a[2] for a in g["hunts"]]


def test_fitted_reuse_and_coupled_actions(fast):
    trees = json.loads(Path("results/v67/trees.json").read_text())
    a, b = run.one(S, trees), run.one(S, trees, True)
    for v in run.VAR:
        for h in run.H:
            assert run.get(a, v, h) == run.get(b, v, h)
    assert a["info"]["hit"] and not a["info"]["dead"]
    check = a["info"]["check"]
    assert all(r[3] == check for r in a["data"]["hit"]["first"]["votes"])
    assert all(r[3] != check for r in a["data"]["full"]["first"]["votes"])


def test_coalition_requires_a_public_alternative():
    assert coalition.alternative([1, 1, 1, 2, None], 1) is None
    assert coalition.alternative([1, 2, 3, 3, 2], 1) == 3
    assert second.can_add([(3, 5)], {0, 1}, 5, {2})
    assert not second.can_add([(0, 5)], {0, 1}, 5, {2})
    assert not second.can_add([(3, 5), (6, 4), (7, 4)], {0, 1}, 5, {2})
    assert not second.can_add([(3, 5)], {0, 1}, 5, {5})


def test_second_only_changes_actual_second_votes(fast):
    seeds = [s for s in range(S, S + 80) if coalition.eligible(s)]
    with second.setup():
        for s in seeds[:6]:
            r = coalition.one(s, None)
            for op in coalition.OPP:
                g = r["data"][op + "-second"]
                assert len(g["designated"]) <= 1
                if not g["designated"]:
                    assert g["ballots"] == r["data"][op + "-crowd"]["ballots"]


def test_peer_boundary_and_simultaneous_revision():
    case = peer.deals()[0]
    calls = []

    def fake(seed, seat, message):
        data = json.loads(message.split("\n")[1])
        expected = {"you", "mafia", "options", "alive", "speech", "votes"}
        if len(calls) >= 4:
            expected.add("initial_in_mafia_order")
            assert data["initial_in_mafia_order"] == "ABAB"
        assert set(data) == expected and data["you"] == seat
        assert set(data["options"].values()) <= set(data["alive"]) - set(data["mafia"])
        assert all(
            set(m)
            == {"speaker", "kind", "day", "context", "target", "targets", "verdict"}
            for m in data["speech"]
        )
        calls.append(data)
        return "ABAB" if len(calls) <= 4 else "B"

    r = peer.evaluate(case, fake)
    assert len(calls) == 8 and r["correct"] == 12 and r["changed"] == 2
    assert r["before"]["choice"] == "A" and r["after"]["choice"] == "B"
    with pytest.raises(ValueError):
        peer.prompt(case[1], dict(A=case[2]["team"][0], B=3), case[2]["team"][0])


def test_missing_response_never_becomes_a_ballot():
    assert peer.parse("AaBb", 4) == "AABB"
    assert peer.parse("AABB", 1) is None and peer.parse("0", 1) is None
    assert peer.parse("[1,0,1,0]", 4) is None
    r = peer.score(["ABAA", None, "ABAA", "ABAA"], "BA?A", {})
    assert r["pairs"] == 6 and r["before"] is r["after"] is r["changed"] is None
