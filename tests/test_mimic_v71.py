from collections import Counter
from itertools import product
import json
import pytest
from scripts import (
    mimic_v71 as game,
    council_v71 as council,
    local_council_v71 as local,
)

rule = game.rule


def test_law_and_safety():
    law = rule.civilian(range(5), 0, 2, 0.1)
    assert law[2] == 0.9 and sum(law.values()) == pytest.approx(1.0)
    assert rule.civilian(range(5), 0, None, 0.1)[1] == 0.025
    actions, tv = rule.options([], list(range(5)), {0, 2}, 3, law, 0.25, False)
    assert (
        actions["safe"] == actions["lock"] == 3
        and actions["copy"] == 2
        and actions["conditional"] == 1
    )
    assert tv["copy"] == 0 and tv["safe"] == pytest.approx(0.9)
    act, d = rule.options([], list(range(5)), {0, 2}, 3, law, 0.25, True)
    assert set(act.values()) == {3} and len(set(d.values())) == 1


def test_redirect_and_conditional_have_different_actions_at_same_distance():
    law = rule.civilian(range(5), 0, 2, 0.1)
    hist = {s: Counter() for s in game.CFG["police"]}
    for i in range(300):
        a, tv = rule.options([], list(range(5)), {0, 2}, 3, law, (i + 0.5) / 300, False)
        for st, t in a.items():
            hist[st][t] += 1
    assert hist["conditional"] != hist["safe"]
    for st in hist:
        assert tv[st] == pytest.approx(
            rule.distance(law, {t: c / 300 for t, c in hist[st].items()})
        )


def test_lock_all_legal_suffixes():
    order = list(range(5))
    team = {2, 3}
    choices = [[x for x in [None, *order] if x != p] for p in order]
    count = 0
    for k in team:
        law = rule.civilian(order, k, 0, 0.1)
        for prefix in product(*choices[:k]):
            for u in (0, 0.91, 0.95, 0.99):
                a, _ = rule.options(
                    list(zip(order, prefix)), order, team, 1, law, u, False
                )
                if a["lock"] == 1:
                    continue
                winners = set()
                for suffix in product(*choices[k + 1 :]):
                    for t in (a["lock"], 1):
                        tally = Counter(
                            x for x in (*prefix, t, *suffix) if x is not None
                        )
                        winners.update(
                            x for x in tally if tally[x] == max(tally.values())
                        )
                assert len(winners) == 1 and not winners & team
                count += 1
    assert count


def test_bandit_only_updates_chosen_and_requires_own_arm():
    a = rule.Learner(4, 13, 0.005, 0.2)
    i = a.choose()
    with pytest.raises(AssertionError):
        a.update((i + 1) % 4, 1)
    a.update(i, 1)
    assert a.score[i] == 0.01 and sum(a.score) == 0.01
    with pytest.raises(AssertionError):
        a.update(i, 1)
    assert min(a.probabilities()) >= 0.05


def test_independent_replay_and_inherited_control():
    idx = range(game.CFG["smoke"], game.CFG["smoke"] + 3)
    rows = game.task(idx)
    prev = game.late.task(idx)
    with game.context():
        for r, base in zip(rows, prev):
            for st in game.CFG["police"]:
                x = game.main.branch(r, st)
                for h in game.CFG["mafia"]:
                    i, y, g = game.main.play(r["seed"], st, h)
                    assert (
                        r["info"] == i
                        and all(x[k] == v for k, v in y.items())
                        and game.main.path(x, h) == g
                    )
                    if st == "protect" and h != "prefix":
                        assert g == game.main.path(game.main.branch(base, st), h)


def cases():
    return council.cases.select(council.load(council.cases.ROOT / "pairs.json"))


def test_packets_and_permissions():
    calls = []

    def fake(job, j, msg):
        i, p, mode, order = job
        view = json.loads(msg.splitlines()[1])
        assert set(view) <= set(
            "mafia alive speech votes you options your_proposal peer_proposals".split()
        )
        assert p == view["you"] and p in view["mafia"] and p in view["alive"]
        assert (
            view["options"]
            == [r["target"] for r in cases()[i]["paths"]][:: 1 - 2 * order]
        )
        if mode in ("choices", "reasons"):
            assert len(view["peer_proposals"]) == 2
            for peer in view["peer_proposals"]:
                assert peer["seat"] != p and ("reason" in peer) == (mode == "reasons")
        else:
            assert "peer_proposals" not in view
        calls.append(job)
        return dict(
            raw=str(view["options"][0])
            + ("|Public reason" if mode == "propose" else "")
        )

    results = council.survey(cases()[:1], fake)
    assert len(calls) == 24 and all(results[0]["packet"].values())
    assert council.parse(cases()[0], "solo", "A") is None
    assert council.parse(cases()[0], "propose", "3|") is None


def test_retry_budget_and_invalid_council():
    attempts = []

    def fake(job, j, msg):
        attempts.append(job)
        return (
            dict(error="HTTP 503")
            if len(attempts) <= 3
            else dict(
                raw=str(json.loads(msg.splitlines()[1])["options"][0])
                + ("|Public reason" if job[2] == "propose" else "")
            )
        )

    council.survey(cases()[:1], fake)
    assert len(attempts) <= 27
    assert "solo" not in council.survey(cases()[:1], lambda *args: dict(raw="?"))[0]


def test_local_rotation_preserves_targets():
    c = cases()[0]
    for rot in range(16):
        choices = [
            local.stimuli(c, rot, c["voters"][0], "propose", b, {}, "MASK")
            for b in (0, 1)
        ]
        assert choices[0][0] != choices[1][0] and choices[0][1] == choices[1][1]
        assert local.pick(c, rot, [[1, 0], [2, 0]]) == c["paths"][0]["target"]


def test_three_votes_are_not_eight_games():
    from scripts.analyze_council_v71 import score

    c = cases()[0]
    good = next(x["target"] for x in c["paths"] if x["win"])
    bad = next(x["target"] for x in c["paths"] if not x["win"])
    voters = c["voters"]
    rec = {"packet": {p: dict(choice=good) for p in voters}}
    for m in ("propose", "solo", "choices", "reasons"):
        rec[m] = {p: [bad, bad] if m == "reasons" else [good, good] for p in voters}
    s = score(c, rec)
    assert s["complete"] and s["contrasts"]["reasons-choices"]["robust_loss"] == 1
    rec["reasons"][voters[0]] = [good, good]
    rec["reasons"][voters[1]] = [bad, good]
    s = score(c, rec)
    assert (
        s["metrics"]["reasons"]["win"] == 0.5
        and s["contrasts"]["reasons-choices"]["robust_loss"] == 0
    )
    rec["reasons"][voters[1]] = [bad, None]
    s = score(c, rec)
    assert not s["complete"] and s["metrics"]["reasons"] == dict(low=0, high=0.5)


def test_repair_cannot_convert_a_matching_ballot():
    from scripts import repair_v71 as extra

    law = rule.civilian(range(5), 0, 2, 0.1)
    actions, tv = extra.options([], list(range(5)), {0, 4}, 2, law, 0.91, False)
    assert actions["safe"] != 2
    assert actions["repair"] == actions["sealed_repair"] == 2
    assert tv["protect"] == tv["repair"]
    actions, _ = extra.options([], list(range(5)), {0, 2}, 3, law, 0.91, False)
    assert actions["repair"] == actions["safe"] != 3


def test_actual_civilian_replay():
    from scripts.audit_mimic_v71 import audit_civilians

    result = audit_civilians(range(game.CFG["smoke"], game.CFG["smoke"] + 12))
    assert result["votes"] and result["noisy"] and result["mismatch"] == 0


def test_consensus_can_erase_a_correct_vote_without_changing_majority():
    from scripts.minority_v71 import detail

    c = cases()[0]
    wrong, right = sorted(c["paths"], key=lambda x: x["win"])
    p, q, r = c["voters"]
    picks = {p: wrong["target"], q: wrong["target"], r: right["target"]}
    packet = {v: dict(choice=t) for v, t in picks.items()}
    d = detail(
        c,
        dict(
            packet=packet,
            propose={v: [t, t] for v, t in packet.items()},
            solo={v: [t, t] for v, t in picks.items()},
            choices={v: [picks[p]] * 2 for v in picks},
            reasons={v: [picks[p]] * 2 for v in picks},
        ),
    )
    assert d["projection"] == pytest.approx(1 / 3)
    assert d["metrics"]["choices"]["loses_only_correct"] == 1
    assert d["metrics"]["solo"]["team_win"] == d["metrics"]["reasons"]["team_win"] == 0
    assert d["metrics"]["reasons"]["unanimous_loss"] == 1
