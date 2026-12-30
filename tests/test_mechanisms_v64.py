from dataclasses import replace
from fractions import Fraction
from mafia_lab.simulation import decision_rng
from math import comb
import pytest

from mafia_lab.engine import Message, Role, from_roles, observe, PublicEvent
from mafia_lab.mechanisms_v64 import (
    imitate,
    local_view,
    masked,
    preference,
    single_choice,
    team_plans,
)
from scripts.run_mechanisms_v64 import CFG, game, one, ref
from scripts.analyze_mechanisms_v64 import geometry


def night_view():
    s = from_roles(
        [
            "mafia",
            "civilian",
            "police",
            "mafia",
            "civilian",
            "police",
            "civilian",
            "civilian",
        ]
    )
    return replace(
        observe(s, 0), day=1, messages=(Message(2, "report", 3, True, "day", 1),)
    )


@pytest.mark.parametrize("board", list(CFG["boards"]))
def test_geometry_matches_contiguous_count(board):
    k = int(board[0])
    n = 4 * k
    d = geometry(board)
    for mode, den in (("safe_late", 1), ("random", n - k)):
        assert Fraction(d[mode]["no_reply"]) == Fraction(n, comb(n, k) * den)
        assert sum(d[mode]["after"].values()) == pytest.approx(1)


def test_legal_crew_and_peer_predictions():
    obs = night_view()
    alt = local_view(obs, 3)
    assert alt.teammates == (0,) and local_view(alt, 0) == obs
    with pytest.raises(ValueError):
        local_view(obs, 2)
    with pytest.raises(ValueError):
        preference(obs, 3, 2, 0.75)
    p = team_plans(obs, 0, 4, 0.75)
    assert team_plans(alt, 0, 4, 0.75) == p
    assert p["prefs"] == [0.25, 0.75] or p["prefs"] == [0.75, 0.25]
    assert team_plans(obs, 0, 2, 0.75) is None
    assert team_plans(replace(obs, alive=(0, 1, 2, 4)), 0, 4, 0.75) is None
    assert team_plans(replace(obs, messages=()), 0, 4, 0.75) is None
    for seed in range(32):
        r = team_plans(obs, seed, 4, 0.75)
        for i, j, forecast, q in r["forecasts"]:
            assert q == r["prefs"][j]
            private = decision_rng(seed, 1, "v64_private", r["team"][i]).random()
            common = decision_rng(seed, 1, "v64_private", r["team"][0]).random()
            assert forecast == int(private < q)
            assert r["common"][j] == int(common < q)
        assert r["choices"]["captain"] == r["choices"]["independent"] == r["private"][0]
        assert r["choices"]["talk"] == max(r["private"])


def test_selective_and_mask():
    obs = night_view()
    assert imitate(obs)
    msg = Message(0, "report", 4, True, "day", 1)
    assert not imitate(replace(obs, messages=(msg,)))
    assert imitate(replace(obs, messages=(replace(msg, verdict=False),)))
    assert imitate(replace(obs, messages=(replace(msg, speaker=3, target=1),)))
    e = PublicEvent("role_reveal", 1, 7, outcome="police")
    b = PublicEvent("vote", 1, ballots=((0, 2),))
    assert masked(replace(obs, public_events=(e, b))).public_events == (b,)


def test_receiver_uses_public_shape():
    obs = night_view()
    r = dict(supported=2, calls={2: 1, 3: 4}, baseline=6)
    assert single_choice(obs, r, "skip") == 6
    assert single_choice(obs, r, "reverse") == 4
    assert single_choice(obs, r, "context") == 1
    msg = replace(obs.messages[0], target=5)
    assert single_choice(replace(obs, messages=(msg,)), r, "context") == 4
    assert (
        single_choice(
            replace(obs, messages=(replace(msg, verdict=False),)), r, "context"
        )
        == 1
    )


@pytest.mark.parametrize(
    "board,seed", [("224", 275000033), ("336", 276000023), ("448", 277000000)]
)
def test_v63_compatibility_and_single_change(board, seed):
    for night in CFG["nights"]:
        for reveal in (False, True):
            expected = ref.run_game(
                board, seed, night, "combined", trace=True, reveal=reveal
            )[0]
            actual = game(
                board,
                seed,
                night=night,
                disclosure="both" if reveal else "none",
                trace=True,
            )[0]
            assert expected == actual
    if board == "224":
        games = {
            k: game(board, seed, night="uniform", receiver=k) for k in CFG["receivers"]
        }
        assert games["M2"]["win"] == 0
        assert all(games[k]["win"] == 1 for k in ("N", "skip", "reverse", "context"))


@pytest.mark.parametrize("board", list(CFG["boards"]))
def test_aliases_and_disclosure(board):
    seed = CFG["smoke"] + 1
    r = one(board, seed)
    full = one(board, seed, full=True)
    for k, g in full["data"].items():
        assert g == r["data"][r["alias"].get(k, k)]
    assert len(r["data"]) + len(r["alias"]) == 43 + int(bool(r["plans"]))
    for n in CFG["nights"]:
        assert r["data"][n + "-good"]["k"] == r["data"][n + "-mafia"]["v"] == 0
    for key in ("start-lottery", "start-both"):
        g = full["data"][key]
        pools = {p: pool for p, pool, t in g["pool"]}
        assert all(t in pools[p] and t != p for p, old, t in g["changes"])
