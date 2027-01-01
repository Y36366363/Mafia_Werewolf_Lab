"""Reconstruct paired outcomes, including no-op deals and rate-matched thinning."""

from collections import Counter
from pathlib import Path
import json
from scipy.stats import binomtest
from scripts import run_cover_v69 as lab
from scripts.analyze_adaptation_v66 import paired

ROOT = lab.ROOT
load = lambda p: json.loads(p.read_text())


def metric(r, style, hunter):
    x = r.get(style, r["pivot"])
    path = x[hunter]
    d = x["day"]
    baseline = r.get("guard", r["pivot"])
    ex = d["exile"]
    roles = r["info"]["roles"]
    victim = path["hunts"][0][2]
    acted = d["intervention"]
    assert all(
        roles[t] != "m" and (not pub or t in pub) for _, _, t, pub in path["hunts"]
    )
    return dict(
        win=path["win"],
        police=int(roles[victim] == "p"),
        actor=int(bool(acted) and acted[0][0] == victim),
        act=int(bool(acted)),
        changed=int(ex != baseline["day"]["exile"]),
        mafia_exit=int(ex is not None and roles[ex] == "m"),
        police_exit=int(ex is not None and roles[ex] == "p"),
    )


def validate(r):
    if "guard" not in r:
        assert not r["pivot"]["day"]["intervention"] and not r["pivot"]["attempts"]
        return
    q = r["guard"]["day"]["votes"]
    for st in lab.STYLES:
        x = r[st]
        d = x["day"]
        assert x["history"]["arm"] == lab.MODEL[d["context"]]["action"]
        tries = x["attempts"]
        if st != "guard":
            assert tries[0] == r["pivot"]["attempts"][0]
        for i, a in enumerate(tries):
            k = a["k"]
            assert q[:k] == d["votes"][:k] and q[k] == [a["actor"], a["old"]]
            assert [p for p, t in q[:k] if t == a["target"]] == [a["first"]]
            assert a["strict"] == (not any(a["own"][1:]))
            assert a["relative"] == (sum(a["own"][1:]) <= sum(a["prior"][1:]))
            assert (
                r["info"]["roles"][a["actor"]] == "p"
                and a["target"] == r["info"]["check"]
                and r["info"]["hit"]
            )
            allowed = st == "pivot" or a[st]
            assert allowed == (bool(d["intervention"]) and i == len(tries) - 1)
            if allowed:
                assert d["votes"][k] == [a["actor"], a["target"]]
                assert d["intervention"] == [
                    [a["actor"], a["old"], a["target"], True, a["projection"], k]
                ]
        if not d["intervention"]:
            assert all(x[k] == r["guard"][k] for k in ("day", *lab.HUNTERS))


def contrast(a, b, primary):
    report = paired(a, b)
    n = report["gain"] + report["loss"]
    if primary:
        report["adjusted"] = min(1, 8 * binomtest(report["gain"], n).pvalue) if n else 1
    return report


def summary(rows, primary):
    candidates = [r for r in rows if "guard" in r]
    patterns = Counter()
    for r in candidates:
        a = r["pivot"]["attempts"][0]
        patterns[f'{sum(a["prior"][1:])}-{sum(a["own"][1:])}'] += 1
    out = dict(
        n=len(rows),
        opportunities=len(candidates),
        mismatch=patterns,
        delayed=sum(
            len(r["relative"]["attempts"]) > 1
            and bool(r["relative"]["day"]["intervention"])
            for r in candidates
        ),
    )
    for h in lab.HUNTERS:
        deals = rows if h == "history" else candidates
        values = {st: [metric(r, st, h) for r in deals] for st in lab.STYLES}
        totals = {
            st: {k: sum(x[k] for x in ar) for k in ar[0]} for st, ar in values.items()
        }
        tests = {}
        for ref in ("guard", "pivot"):
            for key in ("win", "police"):
                tests[key + "-" + ref] = contrast(
                    [x[key] for x in values["relative"]],
                    [x[key] for x in values[ref]],
                    primary and h == "history",
                )
        rate = totals["relative"]["act"] / len(candidates)
        matched = {
            k: rate * totals["pivot"][k] + (1 - rate) * totals["guard"][k]
            for k in totals["pivot"]
        }
        out[h] = dict(n=len(deals), totals=totals, tests=tests, matched=matched)
    return out


def analyze():
    f = load(ROOT / "freeze.json")
    assert f["config"] == lab.CFG
    for p, h in f["assets"].items():
        assert lab.digest(Path(p)) == h, p
    files = load(ROOT / "manifest.json")
    assert set(files) == {"natural.jsonl.gz", "conditional.jsonl.gz"}
    out = {}
    for section in ("conditional", "natural"):
        file = section + ".jsonl.gz"
        assert lab.digest(ROOT / file) == files[file]
        rows = lab.run.read(ROOT, section)
        assert [r["seed"] for r in rows] == lab.seeds(section)
        for r in rows:
            validate(r)
        if section == "natural":
            out[section] = summary(rows, False)
        else:
            for role in "cp":
                group = [
                    r for r in rows if r["info"]["roles"][r["info"]["victim"]] == role
                ]
                assert len(group) == lab.CFG[section][1] and all(
                    r["info"]["hit"] for r in group
                )
                out[role] = summary(group, True)
    return out


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2))
