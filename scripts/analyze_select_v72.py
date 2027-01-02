"""Offline checks and evaluation on the frozen natural and stress splits."""

from collections import Counter
from statistics import mean, stdev
from scripts import select_v72 as lab
from scripts import analyze_mimic_v71 as old

main, cfg = lab.main, lab.CFG
branch, path = main.branch, main.path


def check(r, s):
    x = branch(r, s)
    roles = r["info"]["roles"]
    d = x["day"]
    votes = d["votes"]
    order = [p for p, t in votes]
    assert order == [(r["info"]["victim"] + k) % 16 for k in range(1, 16)]
    team = {p for p in order if roles[p] == "p"}
    assert set(x["knives"]) == set(cfg["mafia"])
    for h, t in x["knives"].items():
        g = path(x, h)
        assert t in order and t != d["exile"] and g["hunts"][0][2] == t
        assert all(
            roles[v] != "m" and (not pub or v in pub) for _, _, v, pub in g["hunts"]
        )
    for a in x["keys"]:
        k, p = a["k"], a["actor"]
        t = a["options"][s]
        assert votes[k] == [p, t] and p in team and t != p and a["old"] not in team
        assert not a["keep"] or len(set(a["options"].values())) == 1
        if t in team:
            assert main.rule.certificates(
                votes[:k], order[k + 1 :], order, team, p, a["old"], t
            )["team"]
        if t == a["old"] or s == "safe":
            continue
        exile = lab.locked(votes[:k], order, team, a["old"], t)
        assert (
            exile is not None
            and exile == d["exile"] == branch(r, "protect")["day"]["exile"]
        )
        if s == "lock":
            continue
        assert a["hit"] and a["old"] == r["info"]["check"] and r["info"]["hit"]
        assert t in (None, a["proposal"]) and a["proposal"] != a["old"]
        if s == "select":
            mafia = int(t is not None and roles[t] == "m")
            assert mafia + int(t != a["proposal"]) < 2
            assert mafia + int(t != a["center"]) <= 1 + int(a["old"] != a["center"])


def train_stats(log):
    out = {}
    for gated in (False, True):
        runs = [r for r in log if r["gated"] == gated]
        assert len(runs) == cfg["runs"]
        counts = Counter()
        for i, r in enumerate(runs):
            assert lab.train((i, gated), r["records"]) == r
            for seed, p, m, flags, w in r["records"]:
                counts.update(
                    rounds=1,
                    town=w,
                    police_gate=int(flags[0]),
                    mafia_gate=int(flags[1]),
                    both=int(all(flags)),
                )
        out["gate" if gated else "all"] = dict(counts)
    return out


def evaluate(history, rows):
    with lab.context():
        matrix = main.matrix(rows)
    uniform = [[1 / len(a)] * len(a) for a in (cfg["pool"], cfg["mafia"])]

    def value(p, q):
        return dict(p=p, q=q, **main.rule.values(matrix, p, q))

    out = dict(matrix=matrix, uniform=value(*uniform))
    for gated, key in [(True, "gate"), (False, "all")]:
        runs = [r for r in history if r["gated"] == gated]
        out[key] = {}
        for stage in ("average", "final"):
            reps = [value(*r[stage]) for r in runs]
            p, q = [[mean(z) for z in zip(*(r[t] for r in reps))] for t in ("p", "q")]
            out[key][stage] = dict(
                reps=reps,
                pooled=value(p, q),
                police_only=value(p, uniform[1]),
                mafia_only=value(uniform[0], q),
            )
    out["paired_runs"] = {}
    for stage in ("average", "final"):
        a, b = [out[k][stage]["reps"] for k in ("gate", "all")]
        out["paired_runs"][stage] = {}
        for field in ("value", "gap"):
            delta = [x[field] - y[field] for x, y in zip(a, b)]
            out["paired_runs"][stage][field] = dict(
                mean=mean(delta),
                sd=stdev(delta),
                positive=sum(v > 0 for v in delta),
                diffs=delta,
            )
    return out


def stats(rows, history, stress):
    if stress:
        assert all(
            r["info"]["roles"][r["info"]["victim"]] == "p" and r["info"]["hit"]
            for r in rows
        )
    stats = {}

    def outcomes(s, h):
        for r in rows:
            x = branch(r, s)
            t = x["knives"][h]
            edits = {a["actor"] for a in x["keys"] if a["options"][s] != a["old"]}
            yield int(r["info"]["roles"][t] == "p"), path(x, h)["win"], int(
                t in edits
            ), int(branch(r, "protect")["knives"][h] in edits)

    for s in cfg["police"]:
        counts = Counter()
        for r in rows:
            check(r, s)
            x = branch(r, s)
            d = x["day"]
            baseline = branch(r, "protect")["day"]
            assert lab.gates(x)[0] == lab.gates(branch(r, "protect"))[0]
            edited = [a for a in x["keys"] if a["options"][s] != a["old"]]
            counts.update(
                changed=int(d["votes"] != baseline["votes"]),
                exile=int(d["exile"] != baseline["exile"]),
                edited=len(edited),
                passed=sum(k["options"][s] is None for k in edited),
                ally=sum(
                    k["options"][s] is not None
                    and r["info"]["roles"][k["options"][s]] == "p"
                    for k in edited
                ),
                active=int(lab.gates(x)[0]),
                different_knife=int(lab.gates(x)[1]),
            )
        hunters = {}
        for h in cfg["mafia"]:
            hit, win, selfhit, orig = map(list, zip(*outcomes(s, h)))
            a, b, _, _ = map(list, zip(*outcomes("protect", h)))

            def contrast(x, y):
                z = old.comparison(x, y)
                if s != "select" or h not in ("joint", "prefix"):
                    z.pop("adjusted")
                return z

            hunters[h] = dict(
                hit=sum(hit),
                win=sum(win),
                self_hit=sum(selfhit),
                was_hit=sum(orig),
                hit_change=contrast(hit, a),
                win_change=contrast(win, b),
            )
        stats[s] = dict(counts, hunters=hunters)
    return dict(n=len(rows), styles=stats, population=evaluate(history, rows))


def summary():
    history = lab.read(lab.ROOT, "online")
    out = dict(train=train_stats(history))
    for s in ("test", "stress"):
        out[s] = stats(lab.read(lab.ROOT, s), history, s == "stress")
    return out


if __name__ == "__main__":
    lab.dump(lab.ROOT / "summary.json", summary())
