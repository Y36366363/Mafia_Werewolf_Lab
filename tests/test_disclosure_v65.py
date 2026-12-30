from dataclasses import replace
from unittest.mock import patch
import pytest
from mafia_lab.engine import from_roles, observe, Message, Investigation, Role
from mafia_lab.disclosure_v65 import release, as_civilian
from mafia_lab.position_table_v65 import row, seat_scores
from mafia_lab import strategies_v16
from scripts.run_disclosure_v65 import CFG, play, one, ref
from scripts.run_extensions_v65 import large, team_game, vote_majority
from scripts.analyze_disclosure_v65 import get


def test_windows_are_local_and_last_words_prevent_repeats():
    roles = [
        "police",
        "civilian",
        "mafia",
        "police",
        "mafia",
        "civilian",
        "civilian",
        "civilian",
    ]
    obs = replace(
        observe(from_roles(roles), 0),
        day=1,
        investigations=(Investigation(1, 1, False),),
    )
    assert release(obs, "first") and not release(obs, "last")
    assert not any(
        release(obs, k)
        for k in ("hit", "hit1", "urgent", "guard", "reply", "day2", "day3", "never")
    )
    assert release(replace(obs, investigations=(Investigation(1, 2, True),)), "hit1")
    report = Message(2, "report", 0, True, "day", 1)
    second = replace(obs, player=3, teammates=(0,), messages=(report,))
    assert all(release(second, k) for k in ("last", "reply", "guard", "urgent"))
    assert not release(second, "first")
    dead = Message(0, "report", 1, False, "last_words", 1)
    assert not release(replace(second, messages=(dead, report)), "reply")
    assert release(replace(obs, day=2), "day2") and not release(
        replace(obs, day=2), "day3"
    )
    assert release(replace(obs, day=3), "day3")
    v = as_civilian(obs, 3)
    assert v.role == Role.CIVILIAN and not v.teammates and not v.investigations


@pytest.mark.parametrize("board", list(CFG["boards"]))
def test_path_reuse_reference_and_pursuit(board):
    seed = CFG["smoke"] + 1
    expected = ref.run_game(board, seed, "position", "combined", trace=True)[0]
    assert play(board, seed, "legacy", "position", trace=True)[0] == expected
    rows = one(board, seed)
    whole = one(board, seed, full=True)
    assert len(whole["data"]) == 38
    for k, x in whole["data"].items():
        assert get(rows, k) == x
        if k == "position":
            continue
        assert not x["compare"]
        for d, method, t, public in x["hunts"]:
            assert not public or (method == "public" and t in public)
            assert method != "read" or (t in x["signals"] and d == 2)
        if "never" in k:
            assert all(c[1] == "last_words" for c in x["claims"])
    for h in CFG["hunters"]:
        assert (
            get(rows, h + "-day2")["ballots"][0]
            == get(rows, h + "-never")["ballots"][0]
        )
        assert all(
            d >= 2 or slot == "last_words"
            for d, slot, *_ in get(rows, h + "-day2")["claims"]
        )


def test_hidden_votes_and_signals():
    for seed in range(CFG["smoke"], CFG["smoke"] + 8):
        for mask in ("none", "speech", "full"):
            out, api, state = play("448", seed, "day2", "read", mask, trace=True)
            assert all(state.roles[p] == Role.POLICE for p in api.traces)
            if mask != "none":
                assert not any(s for s, v in api.traces.values())
            if mask == "full":
                assert api.hidden_votes
                for p, t, q in api.hidden_votes:
                    assert api.ballots[1, False][p] == (
                        t if q is not None and state.roles[q] == Role.POLICE else q
                    )
            for d, slot, p, t, v in api.claims:
                if t is not None:
                    assert v == (state.roles[t] == Role.MAFIA)


@pytest.mark.parametrize("k", [2, 3, 4])
def test_fast_posterior_and_actual_trajectory(k):
    for excluded in [(), (1,), (2, 4), tuple(range(1, k + 2))]:
        assert row(k, excluded) == strategies_v16._posterior_for_mode(
            4 * k, k, 1, 0, excluded, "equal"
        )
    seed = CFG["smoke"] + 31
    expected = large(k, seed)
    with patch.object(strategies_v16, "seat_scores", seat_scores):
        assert large(k, seed) == expected


@pytest.mark.parametrize("k", [5, 6])
def test_extended_weights(k):
    posterior = row(k, (1, 3))
    assert posterior[1] == posterior[3] == 0 and sum(posterior) == k
    assert all(0 <= x <= 1 for x in posterior)


def test_fixed_majority():
    assert vote_majority([1, 0]) == 1 and vote_majority([0, 1]) == 0
    assert vote_majority([0, 1, 1]) == 1
    found = False
    for seed in range(CFG["smoke"], CFG["smoke"] + 8):
        r = team_game(seed)
        if not r["options"]:
            continue
        p = r["options"]
        found = True
        for plan in p["plans"].values():
            assert plan["quiet"] == vote_majority(plan["before"])
            assert plan["talk"] == plan["before"][p["leader"]]
    assert found
