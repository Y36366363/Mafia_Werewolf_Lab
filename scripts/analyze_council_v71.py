"""Offline scoring. Average orders, then rotations, then independent deals."""

from itertools import product
from statistics import mean
import gzip, json
from scripts import local_council_v71 as local

live = local.live
load = live.load
ORDERS = list(product((0, 1), repeat=3))
MODES = ("propose", *live.MODES)
PAIRS = (("choices", "solo"), ("reasons", "choices"), ("reasons", "solo"))


def score(c, rec):
    win = next(x["target"] for x in c["paths"] if x["win"])
    voters = c["voters"]

    def vote(mode, p, b):
        if mode not in rec:
            return None
        x = rec[mode][p][b]
        return x["choice"] if isinstance(x, dict) else x

    metrics = {}
    decisions = {}
    for mode in MODES:
        outcomes = []
        for orders in ORDERS:
            t = [vote(mode, p, b) for p, b in zip(voters, orders)]
            ok = t.count(win)
            missing = t.count(None)
            outcomes.append(
                (int(ok >= 2), int(ok + missing >= 2), int(len(set(t)) == 1), ok / 3)
            )
        lo, hi, agree, personal = map(mean, zip(*outcomes))
        metrics[mode] = dict(low=lo, high=hi)
        if mode in rec and all(
            vote(mode, p, b) is not None for p in voters for b in local.B
        ):
            metrics[mode].update(
                win=lo,
                agreement=agree,
                individual=personal,
                order_flip=mean(vote(mode, p, 0) != vote(mode, p, 1) for p in voters),
                first=mean(
                    vote(mode, p, b) == c["paths"][b]["target"]
                    for p in voters
                    for b in local.B
                ),
            )
            decisions[mode] = [x[0] for x in outcomes]
    contrasts = {}
    for a, b in PAIRS:
        d = dict(
            low=metrics[a]["low"] - metrics[b]["high"],
            high=metrics[a]["high"] - metrics[b]["low"],
        )
        if a in decisions and b in decisions:
            changes = [x - y for x, y in zip(decisions[a], decisions[b])]
            d.update(
                delta=mean(changes),
                gain=changes.count(1) / 8,
                loss=changes.count(-1) / 8,
                robust_gain=int(min(changes) == 1),
                robust_loss=int(max(changes) == -1),
                seat_change=mean(
                    vote(a, p, j) != vote(b, p, j) for p in voters for j in local.B
                ),
            )
        contrasts[a + "-" + b] = d
    packet = [x["choice"] for x in rec["packet"].values() if x]
    return dict(
        complete=len(decisions) == 4,
        initial_split=len(set(packet)) > 1,
        metrics=metrics,
        contrasts=contrasts,
    )


def averages(items):
    if not items:
        return {}
    if isinstance(items[0], dict):
        return {k: averages([x[k] for x in items]) for k in items[0]}
    return mean(items)


def combine(cases, groups):
    records = [
        dict(seed=c["seed"], **averages(group))
        for c, group in zip(cases, groups, strict=True)
    ]
    included = [g for g in groups if all(r["complete"] for r in g)]
    bounds = {
        a
        + "-"
        + b: {
            k: mean(
                mean(r["contrasts"][a + "-" + b][k] for r in group) for group in groups
            )
            for k in ("low", "high")
        }
        for a, b in PAIRS
    }
    return dict(
        complete=len(included),
        bounds=bounds,
        average=averages([averages(g) for g in included]),
        cases=records,
    )


def local_results(cases):
    result = {}
    for name in local.MODELS:
        with gzip.open(local.ROOT / (name + ".json.gz")) as fp:
            raw = json.load(fp)
        assert len(raw["rows"]) == len(cases) * 16
        assert (
            raw["commit"]
            == load(local.Path("results/v70_local") / (name + ".json"))["commit"]
        )
        groups = [[] for c in cases]
        for k, r in enumerate(raw["rows"]):
            i, rot = divmod(k, 16)
            assert (r["case"], r["rotation"]) == (i, rot)
            c = cases[i]
            packet = {}
            rec = dict(packet=packet)
            for mode in MODES:
                answers = {}
                for p in c["voters"]:
                    logits = r[mode][str(p)]
                    assert len(logits) == 2
                    answers[p] = [local.pick(c, rot, [x]) for x in logits]
                    if mode == "propose":
                        u, v = r["evidence"][str(p)][0]
                        packet[p] = dict(
                            choice=local.pick(c, rot, logits),
                            reason="vote" if u >= v else "speech",
                        )
                        assert packet[p] == r["packet"][str(p)]
                rec[mode] = answers
            s = score(c, rec)
            winning = next(x["target"] for x in c["paths"] if x["win"])
            for mode in MODES:
                picks = [local.pick(c, rot, r[mode][str(p)]) for p in c["voters"]]
                s["metrics"][mode]["pooled_win"] = int(picks.count(winning) >= 2)
                s["metrics"][mode]["pooled_agree"] = int(len(set(picks)) == 1)
            s["vote_reason"] = mean(x["reason"] == "vote" for x in packet.values())
            groups[i].append(s)
        result[name] = combine(cases, groups)
    return result


def replay(rows, name):
    lines = [
        json.loads(l) for l in (live.ROOT / (name + ".jsonl")).read_text().splitlines()
    ]
    it = iter(lines)

    def call(job, j, msg):
        r = next(it)
        assert r["job"] == job and r["retry"] == j and r["prompt"] == msg
        return r

    records = live.survey(rows, call)
    assert next(it, None) is None and len(lines) <= 27 * len(rows)
    groups = [[score(c, r)] for c, r in zip(rows, records, strict=True)]
    return dict(
        attempts=len(lines),
        retries=sum(bool(r["retry"]) for r in lines),
        errors=sum("error" in r for r in lines),
        invalid=sum(
            x is None
            for r in records
            for m in MODES
            for pair in r.get(m, {}).values()
            for x in pair
        ),
        **combine(rows, groups),
    )


def official():
    rows = live.data(load(live.ROOT / "freeze.json")["n"])
    return {name: replay(rows, name) for name in live.api.MODELS}


if __name__ == "__main__":
    if (local.ROOT / "manifest.json").exists():
        live.dump(local.ROOT / "summary.json", local_results(live.data(8)))
    if (live.ROOT / "manifest.json").exists():
        live.dump(live.ROOT / "summary.json", official())
