from itertools import product
from collections import Counter
import json
from unittest.mock import patch
from scripts import (
    select_v72 as game,
    anonymous_v72 as live,
    analyze_anonymous_v72 as score,
)
from scripts import analyze_select_v72 as stats


def cases():
    return live.prev.cases.select(live.load(live.cases.ROOT / "pairs.json"))


def test_anonymous_filters_and_word_lengths():
    for reason in (
        "seat eleven is scary",
        "attack 0 now",
        "the first player",
        "favor B please",
        "the former candidate",
        "eleven, a threat",
        "players vote|now",
        "use ① here",
        "last man standing",
    ):
        assert live.public_reason(reason) is None
    assert (
        live.public_reason("Vocal players are dangerous.")
        == "vocal players are dangerous."
    )
    for n in range(3, 19):
        assert all(len(live.neutral(j, n).split()) == n for j in (0, 1))


def test_order_and_rotation_design():
    rot, orders = zip(*live.cases.design())
    assert sorted(rot) == list(range(16)) and Counter(orders) == dict.fromkeys(
        range(8), 2
    )
    for n in (12, 16):
        for j in range(3):
            assert sum((b >> j) & 1 for b in orders[:n]) == n // 2
    for i, c in enumerate(cases()):
        v = live.cases.view(c, i)
        assert sorted(v["public"]["mafia"]) == sorted(
            (p + rot[i]) % 16 for p in c["public"]["mafia"]
        )
        assert v["options"] == [(p["target"] + rot[i]) % 16 for p in c["paths"]]
        assert sorted(v["public"]["votes"][0]) == sorted(
            [(p + rot[i]) % 16, (t + rot[i]) % 16 if t is not None else None]
            for p, t in c["public"]["votes"][0]
        )


def test_privacy_and_matched_reconsideration():
    v = live.cases.view(cases()[0], 0)
    seen = {}

    def fake(job, j, msg):
        i, p, m, o = job
        d = json.loads(msg.splitlines()[1])
        assert set(d) <= set(
            "you options mafia alive speech votes your_proposal anonymous_notes".split()
        )
        assert v["options"][:: 1 - 2 * o] == d["options"]
        assert d["you"] == p and p in v["voters"]
        assert ("anonymous_notes" in d) == (m not in ("solo", "repeat", "propose"))
        for note in d.get("anonymous_notes", []):
            assert ("choice" in note) == (m in ("votes", "both"))
            assert ("reason" in note) == (m in ("why", "both", "text"))
            assert not set(note) - {"choice", "reason"}
        seen[p, m, o] = msg
        return dict(
            raw=str(d["options"][0])
            + ("|organized voters may identify our teammates" if m == "propose" else "")
        )

    r = live.survey(0, v, fake)
    assert len(seen) == 42 and len(r) == 8
    for p in v["voters"]:
        for b in range(2):
            assert seen[p, "solo", b] == seen[p, "repeat", b]

            def notes(m):
                return json.loads(seen[p, m, b].splitlines()[1])["anonymous_notes"]

            for x, y, z, t in zip(*map(notes, ("why", "both", "votes", "text"))):
                assert x["reason"] == y["reason"] and z["choice"] == y["choice"]
                assert len(x["reason"].split()) == len(t["reason"].split())
                assert x["reason"] != t["reason"]


def test_strict_retry_and_drop():
    v = live.cases.view(cases()[0], 0)
    attempts = []

    def error(job, j, msg):
        attempts.append(job)
        return dict(error="HTTP 503")

    r = live.survey(0, v, error)
    assert len(attempts) == 9 and "why" not in r
    score_row = score.score(0, cases()[0], r)
    assert not score_row["complete"] and score_row["limits"]["why"] == [0, 1]
    assert live.parse(v, "propose", "A|kill this player") is None


def test_correct_minority_is_distinct_from_team_rescue():
    c = cases()[0]
    v = live.cases.view(c, 0)
    a, b, q = v["voters"]
    wrong, right = v["options"]
    assert c["paths"][1]["win"]

    def fake(job, j, msg):
        i, p, m, o = job
        t = right if p == q or (p == b and m == "both") else wrong
        return dict(
            raw=str(t) + ("|players threaten our team" if m == "propose" else "")
        )

    rec = live.survey(0, v, fake)
    x = score.score(0, c, rec)
    assert x["complete"] and x["correct"] == 1 and x["minority"]["why"]["retain"] == 1
    assert x["minority"]["why"]["rescue"] == 0 and x["minority"]["both"]["rescue"] == 1
    rec["why"][q][0] = None
    assert not score.score(0, c, rec)["complete"]


def test_locked_exile_even_if_rest_changes():
    team = {2, 4}
    order = list(range(5))
    actions = [[t for t in [None, *order] if t != p] for p in order]
    seen = set()
    for k in team:
        for prefix in product(*actions[:k]):
            for t in actions[k]:
                lead = game.locked(list(zip(order, prefix)), order, team, 0, t)
                if lead is None:
                    continue
                seen.add(t)
                for suffix in product(*actions[k + 1 :]):
                    for v in (0, t):
                        tally = Counter(
                            x for x in (*prefix, v, *suffix) if x is not None
                        )
                        assert {
                            p for p in tally if tally[p] == max(tally.values())
                        } == {lead} and lead not in team
    assert None in seen and seen & team


def test_select_rejects_double_exposure_and_preserves_private():
    args = ([(0, 1), (1, 0), (2, 1), (3, 1)], list(range(5)), {4}, 1, 3, 1, True)
    r = game.selective(*args, False)
    assert r["raw"] == 3 and r["abstain"] is None and r["select"] is None
    assert set(game.selective(*args, True).values()) == {1}


def test_gate_cannot_read_other_arm_or_winner():
    x = {"keys": [dict(options=dict(a=1, b=1))], "knives": dict(a=2, b=1)}
    assert game.gates(x) == [False, True]
    x["keys"][0]["options"]["b"] = None
    x["knives"]["b"] = 2
    assert game.gates(x) == [True, False]


def test_archive_aliases_and_feedback_replay():
    start = game.CFG["smoke"]
    rows = game.task(range(start, start + 2))
    with game.context():
        for r in rows:
            for s in game.CFG["pool"]:
                x = game.main.branch(r, s)
                stats.check(json.loads(json.dumps(r)), s)
                for h in game.CFG["mafia"]:
                    i, y, g = game.main.play(r["seed"], s, h)
                    assert (
                        r["info"] == i
                        and game.main.path(x, h) == g
                        and all(x[k] == v for k, v in y.items())
                    )
    with patch.dict(game.CFG, length=16, online=start):
        for gated in (True, False):
            log = game.train((0, gated))
            assert game.train((0, gated), log["records"]) == log


def test_local_anonymous_evidence_is_not_an_identifier():
    from scripts import local_anonymous_v72 as local

    view = live.cases.view(cases()[0], 0)
    p, q, r = view["voters"]
    packet = {
        s: dict(choice=view["options"][0], reason=local.REASONS[0])
        for s in view["voters"]
    }

    def message(mode):
        return local.prompt(view, p, mode, 0, packet, [q, r])[0]

    before = {k: message(k) for k in live.MODES}
    packet[q]["choice"] = view["options"][1]
    for mode in live.MODES:
        assert (message(mode) != before[mode]) == (mode in ("votes", "both"))
    assert message("solo") == message("repeat")


def test_extra_screen_preserves_preassigned_orders():
    from scripts import minority_v72 as extra

    rot, orders = zip(*extra.design())
    assert len(orders) == 64 and Counter(rot) == dict.fromkeys(range(16), 4)
    assert Counter(orders) == dict.fromkeys(range(8), 8)
    c = cases()[0]
    calls = []

    def fake(batch):
        calls.append(1)
        return [[1, 0]] * 6

    with patch.object(live.cases, "design", extra.design):
        row = extra.experiment([c], fake)[0]
        assert not row["unique"] and len(calls) == 1

        def split(batch):
            return [[0, 1], [0, 1]] + [[1, 0]] * 4

        row = extra.experiment([c], split)[0]
        s = score.score(0, c, row["full"]["record"])
        assert s["complete"] and row["unique"] and s["correct"] == 1
