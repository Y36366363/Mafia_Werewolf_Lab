"""Offline split checks and paired outcomes, with vote feasibility on fixed outsider ballots."""

from pathlib import Path
from collections import Counter
import sys
import json
from scipy.stats import binomtest
from scripts import run_partial_v67 as run
from mafia_lab.partial_v67 import retain
from scripts.analyze_adaptation_v66 import paired


def metrics(rows, v, h):
    c = Counter(kept=0)
    for r in rows:
        info = r["info"]
        check = info["check"]
        roles = info["roles"]
        x = r["data"][v]["first"]
        g = run.get(r, v, h)
        c["n"] += 1
        c["wins"] += g["win"]
        c["exit_change"] += x["exit"] != r["data"]["full"]["first"]["exit"]
        c["checked_exit"] += info["hit"] and x["exit"] == check
        c["mafia_exit"] += x["exit"] is not None and roles[x["exit"]] == "m"
        c["police_exit"] += x["exit"] is not None and roles[x["exit"]] == "p"
        c["flagged_police"] += sum(roles[int(p)] == "p" for p in x["flags"])
        _, _, t, pub = g["hunts"][0]
        c["public"] += bool(pub)
        c["hit_n2"] += roles[t] == "p"
        c["hit_hidden"] += not pub and roles[t] == "p"
        kept = set()
        for p, o, cover, actual, forced, positive, left, prefix in x["votes"]:
            c["total"] += 1
            c["forced"] += forced
            c["checked_votes"] += info["hit"] and actual == check
            if not forced and o != cover:
                c["choice"] += 1
                if actual == o:
                    c["kept"] += 1
                    kept.add(p)
        c["any_retained"] += bool(kept)
        c["retained_killed"] += not pub and t in kept
    return dict(c)


def check(rows, training=False):
    count = 0
    for r in rows:
        info = r["info"]
        roles = info["roles"]
        assert info["hit"] == (roles[info["check"]] == "m")
        assert info["dead"] == (roles[info["victim"]] == "p")
        for v in run.VAR:
            d = r["data"][v]
            x = d["first"]
            count += len(d["paths"])
            ballots = dict(x["ballots"])
            assert len(ballots) == 15
            for p, o, c, a, forced, pos, left, prefix in x["votes"]:
                assert roles[p] == "p" and ballots[p] == a and a != p
                i = list(ballots).index(p)
                assert list(ballots.values())[:i] == prefix
                assert left == sum(roles[j] == "p" for j in list(ballots)[i:])
                assert forced == (c is not None and roles[c] == "p")
                use = forced or retain(
                    v, run.CFG["keep"], r["seed"], p, o, pos, prefix, left
                )
                assert a == (o if use else c)
            for h in ["trail"] if training else run.H:
                g = run.get(r, v, h)
                assert g["hunts"][0][0] == 2
                assert all(
                    roles[t] != "m" and (not pub or t in pub)
                    for _, _, t, pub in g["hunts"]
                )
                if not training and v == "full":
                    assert run.get(r, v, "fit") == run.get(r, v, "old")
    return count


def feasibility(rows):
    c = Counter()
    for r in rows:
        i = r["info"]
        assert i["hit"] and not i["dead"]
        check = i["check"]

        def outside(v):
            return [
                (p, t)
                for p, t in r["data"][v]["first"]["ballots"]
                if i["roles"][p] != "p"
            ]

        ballots = outside("full")
        c["invariant"] += all(outside(v) == ballots for v in run.VAR)
        counts = Counter(t for _, t in ballots if t is not None)
        gap = max(n for t, n in counts.items() if t != check) - counts[check] - 4
        c["tie_possible"] += gap <= 0
        c["lead_possible"] += gap < 0
        c["gap_" + str(gap)] += 1
    return dict(c)


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert f["config"] == run.CFG and f["features"] == list(run.FEATURES)
    for p, h in f["assets"].items():
        assert run.sim.ref.digest(Path(p)) == h, p
    m = json.loads((root / "manifest.json").read_text())
    assert len(m) == 5
    for p, h in m.items():
        assert run.sim.ref.digest(root / p) == h
    simulations = {}
    for split in ["train", "validation", "test"]:
        rows = run.read(root, split)
        simulations[split] = check(rows, split == "train")
        if split == "train":
            trees = run.train(rows)
            assert trees == json.loads((root / "trees.json").read_text())
        if split == "validation":
            selection = run.select(rows)
            assert selection == json.loads((root / "selection.json").read_text())
    a = [r for r in rows if r["info"]["hit"] and not r["info"]["dead"]]
    groups = dict(
        all=rows,
        hit=a,
        clear=[r for r in rows if not r["info"]["dead"] and not r["info"]["hit"]],
        dead=[r for r in rows if r["info"]["dead"]],
    )
    stats = {
        k: {v: {h: metrics(sample, v, h) for h in run.H} for v in run.VAR}
        for k, sample in groups.items()
    }

    def values(v, h):
        return [run.get(r, v, h)["win"] for r in rows]

    def chosen(v):
        return values(v, selection["replies"][v])

    primary = {}
    for v in run.CFG["primary"]:
        x = paired(chosen(v), chosen("full"))
        n = x["gain"] + x["loss"]
        x["adjusted"] = (
            min(1.0, len(run.CFG["primary"]) * binomtest(x["gain"], n).pvalue)
            if n
            else 1.0
        )
        primary[v] = x
    transfer = {v: paired(values(v, "fit"), values(v, "old")) for v in run.VAR}
    return dict(
        simulations=simulations,
        wins=run.wins(rows),
        stats=stats,
        feasible=feasibility(a),
        primary=primary,
        transfer=transfer,
    )


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
