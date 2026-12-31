import json
from types import SimpleNamespace
from unittest.mock import patch
import pytest

from mafia_lab.engine import Role, PublicEvent
from mafia_lab import strategies_v16
from scripts import continuation_v65 as old
from scripts import run_adaptation_v66 as sim
from scripts.fit_adaptation_v66 import PLANS, select, routed
from scripts.analyze_adaptation_v66 import audit, coordination, paired, interaction

S = sim.CFG["smoke"]


@pytest.fixture
def fast():
    with patch.object(strategies_v16, "seat_scores", sim.seat_scores):
        yield


@pytest.mark.parametrize("h", ["chase", "read"])
def test_v65_parity_including_stop(h, fast):
    for t in sim.T:
        seed = S + 21
        base = old.play(seed, h, t, True)
        info, g, _ = sim.play(seed, t, 0, h)
        assert not g["edits"] and g["votes"]
        assert (
            g["win"],
            g["exit"],
            g["claims"],
            g["hunts"],
            g["stopped"],
            info["roles"],
        ) == (
            base["win"],
            base["d1"],
            base["claims"],
            base["hunts"],
            base["stopped"],
            base["roles"],
        )


@pytest.mark.parametrize("i", [1, 4, 5])
def test_death_strata_reuse_and_routing(i, fast):
    row = sim.one(S + i)
    full = sim.one(S + i, full=True)
    assert row["info"] == full["info"]
    if i == 4:
        assert row["info"]["victim"] == row["info"]["check"]
    if i == 5:
        assert row["info"]["dead"]
    assert audit([row]) == 36
    for rate in sim.CFG["noise_percent"]:
        for h in sim.H:
            for plan in PLANS:
                if row["info"]["hit"]:
                    t = plan.split("/")[0]
                else:
                    t = plan.split("/")[1]
                assert routed(row, rate, plan, h) == full["data"][str(rate)][t][h]


def test_only_civilians_change_each_ordinary_vote(fast):
    i, r, _ = sim.play(S + 12, "last", 100, "joint")
    assert len(r["edits"]) == r["votes"] > 0
    assert len({(d, p) for d, p, a, b in r["edits"]}) == r["votes"]
    assert all(i["roles"][p] == "c" and b not in {p, a} for d, p, a, b in r["edits"])
    assert any(d > 1 for d, *_ in r["edits"])
    with pytest.raises(ValueError):
        sim.Trial(S, "last", 101, "chase")


def test_public_trail_ranking_includes_dead_allies_and_excludes_pk():
    obs = SimpleNamespace(
        role=Role.MAFIA,
        player=0,
        teammates=(1,),
        investigations=(),
        day=2,
        rules=SimpleNamespace(n_players=6),
        deaths=[SimpleNamespace(player=5)],
        alive=(0, 2, 3, 4),
        public_events=[
            PublicEvent("vote", 1, ballots=((2, 1), (3, 0), (4, 2))),
            PublicEvent("pk_vote", 1, ballots=((3, 0),)),
            PublicEvent("vote", 2, ballots=((4, 0),)),
        ],
    )
    flags = {4: [True, False], 5: [True, True]}
    assert sim.ranked_target(obs, 3, flags, False) == 2
    assert sim.ranked_target(obs, 3, flags, True) == 4
    obs.public_events = []
    assert sim.ranked_target(obs, 3, {}, True) == 3
    obs.investigations = (1,)
    with pytest.raises(ValueError):
        sim.ranked_target(obs, 3, flags, True)


def test_conditional_mixture_and_primary_tests():
    # Two crossing plans with a unique half-half solution.
    d = select([[0, 10, 10, 10], [10, 0, 10, 10]] + [[0, 0, 0, 0]] * 7, 10)
    assert list(d["mix"].values())[:2] == pytest.approx([0.5, 0.5])
    assert d["replies"][PLANS[0]] == "chase" and d["replies"][PLANS[1]] == "read"
    stat = paired([1] * 12, [0] * 12, True)
    assert stat["adjusted"] == pytest.approx(20 / 4096)
    assert interaction(stat, stat)["delta"] == 0


def test_coordination_and_partial_compliance(fast):
    rows = [sim.team_row(S + i) for i in range(8)]
    stats = coordination(rows)
    assert stats["common"]["peer"] == stats["common"]["pairs"] > 0
    for tag in ("private", "common"):
        c = stats[tag]
        assert c["initial"] == c["quiet"]["unanimous"]
        assert c["talk"]["unanimous"] == stats["eligible"]
        assert c["initial"] <= c["partial_b"]["unanimous"]
    assert stats["private"]["peer"] < stats["private"]["pairs"]
    assert coordination(json.loads(json.dumps(rows))) == stats


def test_disguise_does_not_change_deal_or_expose_hidden_roles(fast):
    from scripts import masking_v66 as mask
    from scripts.verify_adaptation_v66 import check_team

    r = mask.one(S + 4)
    assert check_team(sim.team_row(S + 4)) > 0
    for t in sim.T:
        for h in sim.H:
            plain = sim.get(mask.parts([r], "plain")[0], 10, t, h)
            disguised = sim.get(mask.parts([r], "disguised")[0], 10, t, h)
            assert [c for c in plain["claims"] if c[:2] == [1, "day"]] == [
                c for c in disguised["claims"] if c[:2] == [1, "day"]
            ]
            assert plain == sim.play(S + 4, t, 10, h)[1]
            assert all(not speech for speech, vote in disguised["flags"].values())


def test_confirmation_uses_same_disguise_and_reselects_response(fast):
    from scripts import confirm_adaptation_v66 as confirm
    from scripts import masking_v66 as mask

    choices = confirm.selection()
    assert choices["pure"] == "day2/last"
    assert choices["replies"]["day2/last"] == "trail"
    assert choices["replies"]["day2/day2"] == "chase"
    expanded = confirm.one(S + 1)
    assert expanded["data"] == mask.one(S + 1, True)["disguised"]
