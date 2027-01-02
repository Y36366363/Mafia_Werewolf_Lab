"""Paired evaluation after the last chosen-action update."""

from statistics import mean
from collections import Counter
from scipy.stats import binomtest
from scripts import mimic_v71 as exp
from scripts.analyze_adaptation_v66 import paired

main, cfg = exp.main, exp.CFG
read = exp.run.read


def check(r, st):
    x = main.branch(r, st)
    roles = r["info"]["roles"]
    d = x["day"]
    votes = d["votes"]
    order = [p for p, t in votes]
    assert order == [(r["info"]["victim"] + k) % 16 for k in range(1, 16)]
    team = {p for p in order if roles[p] == "p"}
    tally = Counter(t for _, t in votes if t is not None)
    top = {k for k, v in tally.items() if v == max(tally.values())}
    assert d["exile"] is None or d["exile"] in top
    for a in x["keys"]:
        p, k = a["actor"], a["k"]
        v = a["options"][st]
        assert p in team and votes[k] == [p, v] and p != v
        assert all(0 <= t <= 1 + 1e-10 for t in a["tv"].values())
        assert not a["keep"] or len(set(a["options"].values())) == 1
        if v in team and st != "copy":
            cert = main.rule.certificates(
                votes[:k], order[k + 1 :], order, team, p, a["old"], v
            )
            assert cert["team"] and not top & team
        if st == "lock" and v != a["old"]:
            assert (
                d["exile"] == main.branch(r, "protect")["day"]["exile"]
                and not top & team
            )
    for h, t in x["knives"].items():
        g = main.path(x, h)
        assert roles[t] != "m" and t in order and t != d["exile"]
        assert g["hunts"][0][2] == t and all(
            roles[q] != "m" and (not pub or q in pub) for _, _, q, pub in g["hunts"]
        )


def comparison(a, b):
    s = paired(a, b)
    n = s["gain"] + s["loss"]
    p = binomtest(s["gain"], n).pvalue if n else 1.0
    return dict(s, p=p, adjusted=min(1.0, p * 8))


def population(rows, history):
    with exp.context():
        matrix = main.matrix(rows)
    flat = [[1 / len(x)] * len(x) for x in (cfg["pool"], cfg["mafia"])]

    def evaluate(p, q):
        return dict(p=p, q=q, **main.rule.values(matrix, p, q))

    out = dict(matrix=matrix, uniform=evaluate(*flat))
    for key in ("average", "final"):
        reps = [evaluate(*r[key]) for r in history]
        p, q = [[mean(x) for x in zip(*(r[i] for r in reps))] for i in ("p", "q")]
        out[key] = dict(
            reps=reps,
            pooled=evaluate(p, q),
            police_only=evaluate(p, flat[1]),
            mafia_only=evaluate(flat[0], q),
        )
    return out


def analyze(rows, history, stress):
    n = len(rows)
    results = {}
    if stress:
        assert all(
            r["info"]["hit"] and r["info"]["roles"][r["info"]["victim"]] == "p"
            for r in rows
        )
    for st in cfg["police"]:
        z = Counter()
        for r in rows:
            check(r, st)
            a = main.branch(r, st)
            d = a["day"]
            orig = main.branch(r, "protect")["day"]
            roles = r["info"]["roles"]
            z["different_votes"] += d["votes"] != orig["votes"]
            z["different_exile"] += d["exile"] != orig["exile"]
            z["police_exiled"] += int(
                d["exile"] is not None and roles[d["exile"]] == "p"
            )
            z["mafia_exiled"] += int(
                d["exile"] is not None and roles[d["exile"]] == "m"
            )
            z["private"] += bool(d["intervention"])
            for item in a["keys"]:
                v = item["options"][st]
                z["votes"] += 1
                z["mismatch"] += v != item["center"]
                z["tv_sum"] += item["tv"][st]
                z["partners"] += v is not None and roles[v] == "p"
                z["center_partner"] += (
                    item["center"] is not None and roles[item["center"]] == "p"
                )
                z["changed"] += v != item["old"]
        results[st] = dict(z, tv=z["tv_sum"] / z["votes"], hunters={})
        for h in cfg["mafia"]:

            def series(style):
                for r in rows:
                    x = main.branch(r, style)
                    g = main.path(x, h)
                    yield int(r["info"]["roles"][x["knives"][h]] == "p"), g[
                        "win"
                    ], bool(g["hunts"][0][3])

            hits, wins, pub = zip(*series(st))
            a, b, _ = zip(*series("protect"))
            results[st]["hunters"][h] = dict(
                hit=sum(hits),
                win=sum(wins),
                public=sum(pub),
                hit_change=comparison(hits, a),
                win_change=comparison(wins, b),
            )
    return dict(n=n, styles=results, play=population(rows, history))


def summary():
    history = read(exp.ROOT, "online")
    assert len(history) == cfg["runs"]
    for i, r in enumerate(history):
        assert exp.train(i, r["records"]) == r
    return {
        s: analyze(read(exp.ROOT, s), history, s == "stress")
        for s in ("test", "stress")
    }


if __name__ == "__main__":
    exp.dump(exp.ROOT / "summary.json", summary())
