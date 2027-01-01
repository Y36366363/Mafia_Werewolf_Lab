"""All comparisons use decoded seats and aggregate within each independent deal."""

from collections import Counter
from itertools import product
from statistics import mean
import json
from scripts import replication_v70 as live

B = (0, 1)


def complete(p):
    return len(p) == 16 and all(y in B for y in p.values())


def vector(p, fmt, visible):
    return [p[fmt + str(s) + str(visible) + str(r)] for s, r in product(B, B)]


def show(c, mode):
    return {
        "hidden": 0,
        "visible": 1,
        "credit": int(not c["pair"][-1][0]),
        "guard": int(c["accepted"]),
    }[mode]


def single(c, p, fmt):
    out = {}
    for mode in ("hidden", "visible", "credit", "guard"):
        xs = vector(p, fmt, show(c, mode))
        paths = [c["paths"][i] for i in xs]
        out[mode] = dict(
            win=mean(x["win"] for x in paths),
            alternative=mean(xs),
            mafia_exit=mean(
                x["exile"] is not None and c["roles"][x["exile"]] == "m" for x in paths
            ),
            second=mean(i ^ s for i, (s, r) in zip(xs, product(B, B), strict=True)),
        )
    h, v = [vector(p, fmt, a) for a in B]
    mismatch = lambda a, b: mean(x != y for x, y in zip(a, b, strict=True))
    repeat = mean(mismatch(x[::2], x[1::2]) for x in (h, v))
    order = mean(mismatch(x[:2], x[2:]) for x in (h, v))
    social = mismatch(h, v)
    d = out["visible"]["win"] - out["hidden"]["win"]
    stable = len(set(h)) == len(set(v)) == 1
    result = dict(
        repeat=repeat,
        order=order,
        social=social,
        order_net=order - repeat,
        social_net=social - repeat,
        stable=stable,
        robust_switch=stable and h != v,
        delta=d,
        gain=d > 0,
        loss=d < 0,
    )
    for m, x in out.items():
        for k, y in x.items():
            result[m + "_" + k] = y
    return result


def summarize(rows):
    if not rows:
        return {"n": 0}
    return dict(n=len(rows), **{k: mean(row[k] for row in rows) for k in rows[0]})


def compare(data, results):
    report = {}
    for name, rec in results.items():
        by_case = []
        for c, p in zip(data, rec["picks"], strict=True):
            if not complete(p):
                continue
            by_case.append(
                dict(
                    seed=c["seed"],
                    attack=c["attack"],
                    **{fmt: single(c, p, fmt) for fmt in live.FORMATS},
                )
            )
        report[name] = dict(
            details=by_case,
            **{
                grp: {
                    fmt: summarize(
                        [x[fmt] for x in by_case if grp == "all" or x["attack"] == grp]
                    )
                    for fmt in live.FORMATS
                }
                for grp in ("all", "normal", "imitate")
            },
        )
    both = {}
    for fmt in live.FORMATS:
        cases = []
        for c, a, b in zip(
            data, results["gemini"]["picks"], results["deepseek"]["picks"], strict=True
        ):
            if not (complete(a) and complete(b)):
                continue
            d = {}
            for mode in ("hidden", "visible", "credit", "guard"):
                v = show(c, mode)
                xs = list(zip(vector(a, fmt, v), vector(b, fmt, v), strict=True))
                d[mode + "_agree"] = mean(i == j for i, j in xs)
                d[mode + "_both_win"] = mean(
                    i == j and c["paths"][i]["win"] == 1 for i, j in xs
                )
                d[mode + "_both_lose"] = mean(
                    i == j and c["paths"][i]["win"] == 0 for i, j in xs
                )
            cases.append(d)
        both[fmt] = summarize(cases)
    report["cross_model"] = both
    return report


if __name__ == "__main__":
    records = live.replay()
    print(
        json.dumps(
            compare(live.cases(live.load(live.ROOT / "freeze.json")["n"]), records),
            indent=2,
        )
    )
