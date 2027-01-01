"""Rebuild the history policy and compare the paired public vote experiments."""

from collections import Counter
from pathlib import Path
import json, sys
from scipy.stats import binomtest
from scripts import run_credibility_v68 as run
from scripts.analyze_adaptation_v66 import paired


def compare(x, y, primary=False):
    d = paired(x, y)
    n = d["gain"] + d["loss"]
    if primary:
        d["adjusted"] = min(1.0, 15 * binomtest(d["gain"], n).pvalue) if n else 1.0
    return d


def audit_history(rows):
    past = []
    stages = []
    block = run.CFG["block"]
    for i in range(0, len(rows), block):
        fit = run.policy(past, run.CFG)
        batch = rows[i : i + block]
        used = Counter()
        for r in batch:
            k, h, w = run.feedback(r)
            draw = run.sim.decision_rng(r["seed"], 1, "v68_explore")
            expected = (
                draw.choice(run.CFG["arms"])
                if not i or draw.random() < run.CFG["explore"]
                else fit[k]["action"]
            )
            assert expected == h
            used[h] += 1
            past.append((k, h, w))
        stages.append(
            dict(
                prior=i,
                actions={k: v["action"] for k, v in fit.items()},
                used=used,
                mafia_wins=sum(1 - r["path"]["win"] for r in batch),
            )
        )
    return stages, run.policy(past, run.CFG)


def classify(rows, op):
    c = Counter()
    for r in rows:
        d = r["data"][op + "-crowd"]["day"]
        pair = d["pairs"][0]
        if not pair:
            continue
        t, a, b, x, y, flags = pair
        mafia = all(r["info"]["roles"][p] == "m" for p in (a, b))
        forged = set((a, b)) == set(d["forgers"])
        c["pairs"] += 1
        c["forged"] += forged
        c["both_mafia"] += mafia
        c["flagged"] += any(flags)
        c["flag_mafia"] += mafia and any(flags)
        c["flag_command"] += forged and any(flags)
        c["flag_other"] += not mafia and any(flags)
        c["flag_contradiction"] += flags[0]
        c["flag_common"] += flags[1]
        c["flag_adjacent"] += flags[2]
        c["target_mafia"] += r["info"]["roles"][t] == "m"
        c["flag_target_mafia"] += any(flags) and r["info"]["roles"][t] == "m"
    return dict(c)


def summary(rows, model):
    result = {}
    for op in run.ATTACKS:
        d = {}

        def cases(style):
            return [r["data"][op + "-" + style] for r in rows]

        def vector(style, arm="history"):
            return [(g[arm] or g["history"])["win"] for g in cases(style)]

        for style in run.STYLES:
            c = Counter()
            arms = Counter()
            for r, x, base in zip(rows, cases(style), cases("guard")):
                i = r["info"]
                roles = i["roles"]
                day = x["day"]
                ex = day["exile"]
                g = x["history"]
                assert g["arm"] == model[day["context"]]["action"]
                arms[g["arm"]] += 1
                if x["trail"] is None:
                    assert g["arm"] == "trail"
                for branch in [g, x["trail"] or g]:
                    assert all(
                        roles[p] != "m" and (not pub or p in pub)
                        for _, _, p, pub in branch["hunts"]
                    )
                c["mafia_exit"] += ex is not None and roles[ex] == "m"
                c["police_exit"] += ex is not None and roles[ex] == "p"
                c["check_exit"] += ex == i["check"] and i["hit"]
                c["n2_hit"] += roles[g["hunts"][0][2]] == "p"
                c["wins"] += g["win"]
                c["trail_wins"] += (x["trail"] or g)["win"]
                c["civil_move"] += any(roles[p] == "c" for p, a, b in day["moves"])
                c["intervene"] += bool(day["intervention"])
                if day["intervention"]:
                    assert len(day["intervention"]) == 1
                    p, old, t, passed, proj, _ = day["intervention"][0]
                    assert roles[p] == "p" and t == i["check"] and i["hit"] and t != old
                    assert style == "second" or passed
                    c["exit_changed"] += ex != base["day"]["exile"]
                    c["wins_flipped"] += g["win"] != base["history"]["win"]
                    c["trigger_killed"] += g["hunts"][0][2] == p
                    c["passed"] += passed
                elif style in ("pivot", "second"):
                    assert x == base
            d[style] = dict(c, arms=arms)
        tests = {
            a + "-" + b: compare(vector(a), vector(b), True)
            for a, b in [
                ("credit", "crowd"),
                ("guard", "credit"),
                ("pivot", "guard"),
                ("pivot", "second"),
            ]
        }
        tests["history-trail"] = compare(
            vector("pivot"), vector("pivot", "trail"), True
        )
        result[op] = dict(arms=d, tests=tests, pairs=classify(rows, op))
    return result


def analyze(root):
    freeze = json.loads((root / "freeze.json").read_text())
    assert freeze["config"] == run.CFG
    for k, h in freeze["assets"].items():
        assert run.sim.ref.digest(Path(k)) == h, k
    files = json.loads((root / "manifest.json").read_text())
    assert set(files) == {
        "history.jsonl.gz",
        "natural.jsonl.gz",
        "test.jsonl.gz",
        "learned.json",
    }
    for k, h in files.items():
        assert run.sim.ref.digest(root / k) == h
    report = {}
    for split in ("history", "test", "natural"):
        rows = run.read(root, split)
        assert [r["seed"] for r in rows] == run.seeds(split)
        if split == "history":
            report["stages"], model = audit_history(rows)
            assert model == json.loads((root / "learned.json").read_text())
        else:
            report[split] = summary(rows, model)
            if split == "natural":
                for op in run.ATTACKS:
                    for stat in report[split][op]["tests"].values():
                        stat.pop("adjusted")
    return report


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
