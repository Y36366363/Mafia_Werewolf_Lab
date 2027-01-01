"""Paired validation and frozen population diagnostics. No provider requests."""

from collections import Counter
from contextlib import nullcontext
from pathlib import Path
import json
from scipy.stats import binomtest
from scripts import run_ally_v70 as main
from scripts import late_ally_v70 as late
from scripts.analyze_adaptation_v66 import paired


def load(p):
    return json.loads(p.read_text())


def check(r, style):
    x = main.branch(r, style)
    d = x["day"]
    votes = d["votes"]
    order = [p for p, t in votes]
    i = r["info"]
    roles = i["roles"]
    assert order == [(i["victim"] + k) % 16 for k in range(1, 16)]
    team = {p for p in order if roles[p] == "p"}
    scores = Counter(t for p, t in votes if t is not None)
    leaders = {p for p in scores if scores[p] == max(scores.values())}
    assert d["exile"] is None or d["exile"] in leaders
    actions = []
    for a in x["keys"]:
        k, p = a["k"], a["actor"]
        v = a["options"][style]
        assert votes[k] == [p, v] and p in team and v != p and a["old"] not in team
        if v not in team:
            continue
        cert = main.rule.certificates(
            votes[:k], order[k + 1 :], order, team, p, a["old"], v
        )
        saved = a["cert"][str(v)] if "cert" in a else a
        assert all(saved[h] == z for h, z in cert.items())
        assert cert["target"] and v not in leaders and v != d["exile"]
        if style != "target":
            assert cert["team"] and not leaders & team
        if style in ("sealed", "lock"):
            assert (
                cert["lock"]
                and cert["leader"]
                == d["exile"]
                == main.branch(r, "protect")["day"]["exile"]
            )
        actions.append((p, v))
    assert [(p, t) for p, t in votes if p in team and t in team] == actions
    for h, t in x["knives"].items():
        path = main.path(x, h)
        assert path["hunts"][0][2] == t and all(
            roles[q] != "m" and (not pub or q in pub) for _, _, q, pub in path["hunts"]
        )
    return actions


def audit(rows):
    result = {}
    for st in main.CFG["police"]:
        c = Counter()
        hunts = {h: Counter() for h in main.CFG["mafia"]}
        examples = []
        for r in rows:
            x = main.branch(r, st)
            ref = main.branch(r, "protect")
            roles = r["info"]["roles"]
            actions = check(r, st)
            a, b = x["day"]["exile"], ref["day"]["exile"]
            c["keys"] += len(x["keys"])
            c["changed_votes"] += x["day"]["votes"] != ref["day"]["votes"]
            c["voted"] += bool(actions)
            c["ally_votes"] += len(actions)
            c["changed_exile"] += a != b
            c["mafia_exit"] += a is not None and roles[a] == "m"
            c["police_exit"] += a is not None and roles[a] == "p"
            if actions and len(examples) < 3:
                examples.append(r["seed"])
            for h, m in hunts.items():
                g = main.path(x, h)
                base = main.path(ref, h)
                target = x["knives"][h]
                old = ref["knives"][h]
                m["wins"] += g["win"]
                m["gain"] += g["win"] > base["win"]
                m["loss"] += g["win"] < base["win"]
                m["police"] += roles[target] == "p"
                m["knife_changed"] += target != old
                m["saved"] += roles[target] != "p" and roles[old] == "p"
                m["extra"] += roles[target] == "p" and roles[old] != "p"
                for person, idx in [("actor", 0), ("recipient", 1)]:
                    seats = {pair[idx] for pair in actions}
                    m[person] += target in seats
                    m[person + "_base"] += old in seats
        result[st] = dict(counts=c, hunts=hunts, examples=examples)
    return result


def primary(rows):
    out = {}
    for h in ("joint", "second"):
        for kind in ("police", "win"):

            def value(r, st):
                x = main.branch(r, st)
                if kind == "win":
                    return main.path(x, h)["win"]
                return int(r["info"]["roles"][x["knives"][h]] == "p")

            d = paired(
                [value(r, "team") for r in rows], [value(r, "protect") for r in rows]
            )
            n = d["gain"] + d["loss"]
            d["adjusted"] = min(1, 8 * binomtest(d["gain"], n).pvalue) if n else 1
            out[h + "-" + kind] = d
    return out


def analyze(module):
    root = module.ROOT
    f = load(root / "freeze.json")
    assert f["config"] == module.CFG
    for p, v in f["assets"].items():
        assert main.digest(Path(p)) == v, p
    files = load(root / "manifest.json")
    assert set(files) == {
        "learned.json",
        "train.jsonl.gz",
        "test.jsonl.gz",
        "stress.jsonl.gz",
    }
    for p, h in files.items():
        assert main.digest(root / p) == h
    fit = load(root / "learned.json")
    report = {}
    with late.context() if module is late else nullcontext():
        for name in ("train", "test", "stress"):
            rows = main.run.read(root, name)
            assert [r["seed"] for r in rows] == main.seeds(name)
            if name == "stress":
                assert all(
                    r["info"]["roles"][r["info"]["victim"]] == "p" and r["info"]["hit"]
                    for r in rows
                )
            if name == "train":
                assert main.fit(rows) == fit
            matrix = main.matrix(rows)
            groups = audit(rows)
            scores = {
                k: main.rule.values(matrix, *fit[k]) for k in ("average", "final")
            }
            scores["initial"] = main.rule.values(
                matrix, fit["history"][0]["p"], fit["history"][0]["q"]
            )
            report[name] = dict(
                n=len(rows), groups=groups, matrix=matrix, scores=scores
            )
            if name != "train" and module is main:
                report[name]["tests"] = primary(rows)
    return report


if __name__ == "__main__":
    import sys

    print(json.dumps(analyze({"main": main, "late": late}[sys.argv[1]]), indent=2))
