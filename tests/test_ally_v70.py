from collections import Counter
from itertools import product
from unittest.mock import patch
import json
import pytest
from scripts import run_ally_v70 as main
from scripts import late_ally_v70 as late
from scripts import replication_v70 as live
from scripts import analyze_replication_v70 as social
from scripts import analyze_ally_v70 as stats

rule = main.rule


def test_certificates_all_legal_completions():
    order = list(range(5))
    team = {0, 2, 4}
    choices = [[None] + [p for p in order if p != q] for q in order]
    n = Counter()
    for k in team:
        for b in team - {k}:
            for prefix in product(*choices[:k]):
                pre = list(zip(order[:k], prefix))
                for old in [1, 3, None]:
                    a = rule.certificates(pre, order[k + 1 :], order, team, k, old, b)
                    for suffix in product(*choices[k + 1 :]):
                        tally = Counter(
                            t for t in (*prefix, b, *suffix) if t is not None
                        )
                        leaders = {t for t in tally if tally[t] == max(tally.values())}
                        if a["target"]:
                            assert b not in leaders
                            n["target"] += 1
                        if a["team"]:
                            assert not leaders & team
                            n["team"] += 1
                        if a["lock"]:
                            assert leaders == {a["leader"]} and not leaders & team
                            orig = Counter(
                                t for t in (*prefix, old, *suffix) if t is not None
                            )
                            assert {
                                p for p in orig if orig[p] == max(orig.values())
                            } == leaders
                            n["lock"] += 1
    assert n["target"] > n["team"] > n["lock"] > 0


def test_tie_is_unsafe_and_partner_cannot_self_vote():
    a = rule.certificates([(0, 3), (1, 0)], [3], [0, 1, 2, 3], {1, 2, 3}, 2, 0, 3)
    assert a["ceiling"] == 2 and not a["target"]
    b = rule.certificates([(0, 1), (1, 0)], [], [0, 1, 2], {2, 1}, 2, 0, 1)
    assert not b["target"]
    c = rule.certificates([(0, 1), (1, 0)], [], [0, 1, 2], {0, 2}, 2, 1, 0)
    assert not c["team"]


def test_population_update_simultaneous():
    cfg = dict(pool=["a", "b"], mafia=["x", "y"], eta=8, explore=0.1)
    result = rule.train([[[1.0, 1.0], [1.0, 0.0]]], cfg)
    assert result["average"] == [[0.5, 0.5], [0.5, 0.5]]
    p, q = result["final"]
    assert p[0] == pytest.approx(q[1]) and 0.5 < p[0] < 0.95
    assert result["history"][0]["gap"] == 0.5


@pytest.mark.parametrize("module", [main, late])
def test_branch_alias_parity(module):
    idx = range(module.CFG["smoke"], module.CFG["smoke"] + 4)
    rows = module.task(idx)
    with (
        late.context() if module is late else stats.nullcontext(),
        patch.object(
            main.run.sim.strategies_v16, "seat_scores", main.run.sim.seat_scores
        ),
    ):
        for r in rows:
            for st in module.CFG["police"]:
                x = main.branch(r, st)
                for h in module.CFG["mafia"]:
                    i, y, g = main.play(r["seed"], st, h)
                    assert (
                        i == r["info"]
                        and main.path(x, h) == g
                        and all(x[k] == v for k, v in y.items())
                    )
            _, day, g, _ = main.lab.play(r["seed"], "relative", "joint")
            day.pop("moves")
            assert day == r["paths"]["protect"]["day"] and g == main.path(
                r["paths"]["protect"], "joint"
            )


def test_replication_visibility_and_exact_repeat():
    data = live.cases(16)
    seen = {}

    def ask(job, j, msg):
        i, f, s, v, r = job
        info = json.loads(msg.split("\n")[1])
        assert set(info) == {"you", "alive", "speech", "options"} | (
            {"earlier_votes_in_order"} if v else set()
        )
        assert not j
        if r:
            assert seen[i, f, s, v] == msg
        else:
            seen[i, f, s, v] = msg
        return dict(raw="B" if f == "letters" else str(info["options"][s]))

    out = live.survey(data, ask)
    assert len(seen) == 128
    for c, p in zip(data, out):
        label = social.single(c, p, "letters")
        seat = social.single(c, p, "seats")
        assert label["order"] == 1 and seat["order"] == 0
        assert label["social"] == seat["repeat"] == 0
        assert seat["visible_alternative"] == 0 and label["visible_second"] == 1


def test_noise_and_robust_switch():
    c = live.cases(8)[0]
    picks = {
        "seats" + str(s) + str(v) + str(r): r for s, v, r in product(range(2), repeat=3)
    }
    a = social.single(c, picks, "seats")
    assert a["repeat"] == 1 and not a["stable"]
    flips = {k: int(k[-2]) for k in picks}
    b = social.single(c, flips, "seats")
    assert b["robust_switch"] and b["social_net"] == 1 and not b["order"]
    assert live.parse(c, "seats", 0, "A") is None


def test_no_invalid_content_retry():
    cases = live.cases(8)
    calls = []
    result = live.survey(cases, lambda *x: calls.append(x) or dict(raw="invalid"))
    assert len(calls) == 128 and not any(social.complete(p) for p in result)
    calls.clear()
    live.survey(cases, lambda *x: calls.append(x) or dict(error="ReadTimeout"))
    assert len(calls) == 140


def test_matched_arm_requires_unique_nonofficer_leader():
    from scripts.matched_ballot_v70 import winner

    order = range(6)
    team = {1, 4}
    prefix = [(0, 3), (1, 3), (2, 3), (3, 0)]
    assert winner(prefix, [5], 1, order, team) == 3
    assert winner(prefix, [5], 0, order, team) is None
    assert winner(prefix, [5], 1, order, team | {3}) is None


def test_local_crossed_design():
    from scripts import local_bias_v70 as local

    c = live.cases(8)[0]
    assert len(set(local.design())) == 3072
    for fmt in (-1, 0, 1):
        for rotation in range(16):
            x, ans = local.stimulus(c, rotation, False, 0, fmt, "[MASK]")
            y, ans2 = local.stimulus(c, rotation, True, 1, fmt, "[MASK]")
            assert ans == ans2 and "Earlier votes" not in x and "Earlier votes" in y
            assert x.count("[MASK]") == 1
            if fmt == -1:
                assert ans == [
                    str((p["target"] + rotation) % 16 + 1) for p in c["paths"]
                ]
            else:
                assert ans[0] == "AB"[fmt]


def test_uncertainty_contains_both_invalid_completions():
    from scripts.sensitivity_v70 import missing_bounds

    c = {"paths": [{"win": 0}, {"win": 1}]}
    picks = {
        "seats" + str(s) + str(v) + str(r): 0 for s, v, r in product(range(2), repeat=3)
    }
    picks["seats010"] = None
    x = missing_bounds(c, picks)
    assert x["low"] == 0 and x["high"] == 0.25
    picks["seats101"] = None
    x = missing_bounds(c, picks)
    assert x["low"] == -0.25 and x["high"] == 0.25


def test_identical_model_choices_count_shared_loss():
    c = dict(
        paths=[dict(win=0, exile=0), dict(win=1, exile=1)],
        roles="cm",
        pair=[None, [False, False, False]],
        accepted=True,
        seed=1,
        attack="normal",
    )
    p = {f + str(s) + str(v) + str(r): v for f, s, v in live.CELLS for r in (0, 1)}
    summary = social.compare([c], {k: dict(picks=[p]) for k in live.MODELS})
    x = summary["cross_model"]["seats"]
    assert x["hidden_agree"] == x["visible_agree"] == 1
    assert x["hidden_both_lose"] == x["visible_both_win"] == 1


def test_order_balanced_agreement_and_direction():
    from scripts import agreement_v70 as agreement

    c = {
        "paths": [{"win": 1}, {"win": 0}],
        "pair": [None, [False, False, False]],
        "accepted": True,
    }
    a = {f + str(o) + str(v) + str(r): o for f, o, v in live.CELLS for r in (0, 1)}
    b = {k: 1 - x for k, x in a.items()}
    result = agreement.per_case(c, a, b, "seats", "hidden")
    assert result["aligned_agree"] == 0 and result["separate_agree"] == 0.5
    assert agreement.balanced_change(a, "seats")["product"] == 0
