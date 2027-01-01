import json
from unittest.mock import patch
import pytest
from scripts import run_cover_v69 as lab
from scripts import analyze_cover_v69 as stats
from scripts import selective_v69 as llm
from scripts import select_cases_v69 as sample

run = lab.run


@pytest.mark.parametrize("seed,accept", [(326000039, False), (326000535, True)])
def test_v68_replay_and_cover_gate(seed, accept):
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        r = lab.one(seed)
        stats.validate(json.loads(json.dumps(r)))
        for st in ("pivot", "guard"):
            assert run.game(seed, st, "normal", lab.MODEL) == (
                r["info"],
                r[st]["day"],
                r[st]["history"],
            )
        attempt = r["pivot"]["attempts"][0]
        assert attempt["relative"] == accept and not attempt["strict"]
        assert r["relative"]["day"] == r["pivot" if accept else "guard"]["day"]
        assert r["strict"]["day"] == r["guard"]["day"]


def test_cover_replay_is_stripped_of_privileged_state():
    seen = []

    def observe(v, policy, retain):
        seen.append(v)
        return original(v, policy, retain=retain)

    original = lab.cover.explain
    with (
        patch.object(lab.cover, "explain", observe),
        patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores),
    ):
        lab.play(326000039, "relative", "history")
    assert [v.player for v in seen[:2]] == [1, 3]
    assert all(
        v.role == run.Role.CIVILIAN
        and not v.teammates
        and not v.investigations
        and not v.public_events
        for v in seen
    )


def test_later_tie_break_uses_first_day_order():
    from types import SimpleNamespace as NS

    v = NS(
        investigations=(),
        alive=(0, 1, 2, 3),
        public_events=[NS(kind="vote", ballots=[(2, 3), (0, 3)])],
        deaths=[NS(player=1)],
        rules=NS(n_players=4),
    )
    with patch.object(lab.cover, "teammates", return_value={3}):
        assert lab.cover.latest(v, 2, {}, True) == 0
        assert lab.cover.latest(v, 2, {2: [False, True]}, True) == 2


def test_selection_independent_of_winning_side_and_counterbalanced():
    rows = run.read(sample.ROOT, "cases")
    data = llm.cases()
    for c in rows:
        for path in c["paths"]:
            path["win"] = 1 - path["win"]
    assert [c["seed"] for c in sample.select(rows)] == [c["seed"] for c in data]
    for g in set(llm.GROUPS):
        cases = [c for i, c in enumerate(data) if llm.GROUPS[i % 4] == g]
        for a in "AB":
            for v in (True, False):
                assert (
                    sum(
                        c["visible_first"] == v and c["alternative"] == a for c in cases
                    )
                    == len(cases) // 4
                )


def test_transport_budget_and_no_retry_on_content():
    data = llm.cases()
    log = []

    def intermittent(i, mode, msg, j):
        log.append((i, mode, j))
        return dict(raw="A") if j or len(log) > 48 else dict(error="ProxyError")

    result = llm.survey(data, intermittent)
    assert len(log) == 120 and all(x["complete"] for x in result)
    log.clear()
    rows = llm.survey(data, lambda *args: log.append(args) or dict(raw="invalid"))
    assert len(log) == 32 and not any(x["complete"] for x in rows)


def test_revisions_use_same_initial_without_cross_talk():
    def ask(i, mode, msg, j):
        data = json.loads(msg.split("\n")[1])
        assert ("earlier_votes_in_order" in data) == (mode == "visible")
        assert data.get("your_initial") == ("A" if mode != "initial" else None)
        assert not set(data) & {
            "roles",
            "pair",
            "attack",
            "paths",
            "seed",
            "investigations",
            "accepted",
        }
        return dict(raw="B" if mode == "visible" else "A")

    cases = llm.cases()
    results = llm.summarize(cases, llm.survey(cases, ask))
    assert results["all"]["visible"]["private_switch"] == 32
    assert results["all"]["credit"]["private_switch"] == 16
    assert results["all"]["guard"]["private_switch"] == 8


def test_live_archive_offline_replay():
    assert llm.replay() == llm.load(llm.ROOT / "summary.json")


def test_counter_restores_live_order_across_seat_zero():
    from scripts import second_hunt_v69 as counter

    row = counter.task([329000530])[0]
    v = row["data"]["relative"]
    assert v["day"]["votes"][:3] == [(8, 14), (9, 4), (10, 14)]
    assert v["signal"] == ("hunt", 8, 10)
    assert v["joint"]["hunts"][0][2] == 8
    assert v["counter"]["hunts"][0][2] == 10
