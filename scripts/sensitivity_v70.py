"""Post hoc diagnostics for incomplete answer sets and simultaneous learning."""

from itertools import product
from collections import Counter
from statistics import mean
from pathlib import Path
import json
from scripts import analyze_replication_v70 as social
from scripts import readapt_v70 as adapt

live = social.live
B = (0, 1)


def missing_bounds(c, picks):
    """Each invalid response may stand for either legal option, independently."""
    result = Counter()
    for order, vis, rep in product(B, B, B):
        x = picks["seats" + str(order) + str(vis) + str(rep)]
        ys = [c["paths"][y]["win"] for y in (B if x is None else [x])]
        result["invalid"] += x is None
        result["low"] += (min(ys) if vis else -max(ys)) / 4
        result["high"] += (max(ys) if vis else -min(ys)) / 4
    return result


def archive():
    # Matched repeat pairs remain within the same original session and model.
    results = {}
    for folder, provider in [("v62", "deepseek"), ("v62_completed", "gemini")]:
        path = Path("results") / folder / "calls.jsonl"
        rows = [
            x
            for x in map(json.loads, path.read_text().splitlines())
            if x.get("provider") == provider and x["board"] == "448" and "raw" in x
        ]
        pairs = []
        for seat in sorted({x["seat"] for x in rows}):
            a, b = [x for x in rows if x["seat"] == seat]
            assert a["prompt"] == b["prompt"] and a["model"] == b["model"]
            pairs.append([a["raw"], b["raw"]])
        results[provider] = dict(
            pairs=pairs,
            different=sum(a != b for a, b in pairs),
            file=str(path),
            digest=live.digest(path),
        )
    return results


def models():
    data = live.cases(16)
    raw = live.replay()
    report = {}
    for name, d in raw.items():
        bounds = [missing_bounds(c, p) for c, p in zip(data, d["picks"], strict=True)]
        complete = [
            (c, p) for c, p in zip(data, d["picks"], strict=True) if social.complete(p)
        ]
        rows = [social.single(c, p, "seats") for c, p in complete]
        order0 = [x for x in rows if not x["order"]]
        report[name] = dict(
            invalid=sum(x["invalid"] for x in bounds),
            low=mean(x["low"] for x in bounds),
            high=mean(x["high"] for x in bounds),
            all_letters=social.summarize(
                [
                    social.single(c, p, "letters")
                    for c, p in zip(data, d["picks"], strict=True)
                ]
            ),
            invariant=social.summarize(order0),
            both_orders={
                str(o): mean(
                    c["paths"][p["seats" + str(o) + "1" + str(r)]]["win"]
                    - c["paths"][p["seats" + str(o) + "0" + str(r)]]["win"]
                    for c, p in complete
                    for r in B
                )
                for o in B
            },
        )
    return report


def exposure(rows):
    main = adapt.main
    out = {}
    for st in ("raw", "sealed", "shield", "noise"):
        t = Counter()
        for r in rows:
            y = main.branch(r, st)
            b = main.branch(r, "protect")
            if y == b:
                continue
            for a in y["keys"]:
                target = a["options"][st]
                if target == a["old"]:
                    continue
                t["votes"] += 1
                t["followed_raw"] += target == a["proposal"]
                t["left_raw"] += a["old"] == a["proposal"]
            t["changed_deals"] += 1
            t["day1_changed"] += y["day"]["exile"] != b["day"]["exile"]
            for h in ("watch", "recipient"):
                t[h + "_same_exile_losses"] += (
                    main.path(y, h)["win"] < main.path(b, h)["win"]
                    and y["day"]["exile"] == b["day"]["exile"]
                )
        out[st] = t
    return out


def main():
    raw = adapt.main.run.read
    return dict(
        uncertainty=models(),
        old_448=archive(),
        exposures={s: exposure(raw(adapt.late.ROOT, s)) for s in ("test", "stress")},
        holdout=exposure(raw(adapt.ROOT, "holdout")),
    )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
