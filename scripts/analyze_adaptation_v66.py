"""Paired analysis on held-out deals with the preselected training responses."""

from collections import Counter
from itertools import permutations
import json
from pathlib import Path
import sys
import numpy as np
from scipy.stats import binomtest
from scripts.run_adaptation_v66 import CFG, H, T, get, ref, vote_majority
from scripts.fit_adaptation_v66 import PLANS, fit, read, routed, wins
from scripts.analyze_coordination_v63 import effect
from mafia_lab.countervote_statistics_v51 import _binomial_bounds

BASE = "last/last"


def paired(a, b, primary=False):
    assert len(a) == len(b) > 0
    delta = [x - y for x, y in zip(a, b)]
    m = effect(delta)
    if primary:
        k = m["gain"] + m["loss"]
        m["adjusted"] = min(1.0, 10 * binomtest(m["gain"], k).pvalue) if k else 1.0
    return m


def expanded(m):
    n = m["n"]
    switches = m["gain"] + m["loss"]
    freq = _binomial_bounds(switches, n, 0.025 * 0.2 / 2)
    share = (
        _binomial_bounds(m["gain"], switches, 0.025 * 0.8 / 2)
        if switches
        else (0.0, 1.0)
    )
    vals = [f * (2 * s - 1) for f in freq for s in share]
    return min(vals), max(vals)


def interaction(hit, clear):
    a, b = expanded(hit)
    c, d = expanded(clear)
    return dict(delta=hit["delta"] - clear["delta"], ci95=[a - d, b - c])


def diagnostics(rows, rate, t, h):
    c = Counter()
    for r in rows:
        x = get(r, rate, t, h)
        roles = r["info"]["roles"]
        _, method, target, pub = x["hunts"][0]
        c["wins"] += x["win"]
        c["edits"] += len(x["edits"])
        c["votes"] += x["votes"]
        c["flags"] += len(x["flags"])
        c["civil_flags"] += sum(roles[int(p)] == "c" for p in x["flags"])
        c["read"] += method == "read"
        c["read_civil"] += method == "read" and roles[target] == "c"
        c["public"] += bool(pub)
        c["hit"] += roles[target] == "p"
        c["d1_mafia"] += x["exit"] is not None and roles[x["exit"]] == "m"
        c["d1_police"] += x["exit"] is not None and roles[x["exit"]] == "p"
    return dict(c)


def timing(rows, rate, pin):
    fixed = pin["replies"][BASE]
    main = rate == CFG["primary_noise"]
    groups = {"hit": [], "clear": [], "dead": [], "dead_clear": [], "live_clear": []}
    for r in rows:
        i = r["info"]
        tag = "dead" if i["dead"] else "hit" if i["hit"] else "clear"
        groups[tag].append(r)
        if tag == "clear":
            groups["dead_clear" if i["victim"] == i["check"] else "live_clear"].append(
                r
            )
    strata = {}
    for tag, g in groups.items():
        strata[tag] = dict(n=len(g), wins=wins(g, rate) if g else [])
        if tag in ("hit", "clear"):

            def outcomes(t):
                return [get(r, rate, t, fixed)["win"] for r in g]

            strata[tag]["tests"] = {
                t: paired(outcomes("last"), outcomes(t), main) for t in T[1:]
            }
    diffs = {
        t: interaction(strata["hit"]["tests"][t], strata["clear"]["tests"][t])
        for t in T[1:]
    }
    counts = wins(rows, rate)
    reply = pin["replies"]

    def values(p, h):
        return [routed(r, rate, p, h)["win"] for r in rows]

    refvec = values(BASE, fixed)
    response = {}
    for p in PLANS:
        a, b = p.split("/")
        vec = values(p, reply[p])
        response[p] = dict(
            hunter=reply[p],
            wins=sum(vec),
            vs_base=paired(vec, refvec, main and a != b),
            vs_chase=paired(vec, values(p, "chase")),
        )
    mix = [
        sum(pin["mix"][p] * counts[j][k] for j, p in enumerate(PLANS))
        for k in range(len(H))
    ]
    return dict(
        fixed=fixed,
        strata=strata,
        interactions=diffs,
        counts=counts,
        response=response,
        mix=mix,
        mix_selected=mix[H.index(pin["mix_reply"])],
        diagnostics={t: {h: diagnostics(rows, rate, t, h) for h in H} for t in T},
    )


def coordination(rows):
    eligible = [r for r in rows if r["options"]]
    result = dict(n=len(rows), eligible=len(eligible))
    for label in ["a", "b"]:
        result[label] = dict(
            mafia_wins=sum(1 - r[label]["win"] for r in rows),
            hits=sum(r["info"]["roles"][r[label]["hunts"][0][2]] == "p" for r in rows),
        )
    outcomes = {key: [1 - r[key]["win"] for r in rows] for key in ("a", "b")}
    for tag in ("private", "common"):
        c = Counter()
        for r in eligible:
            p = r["options"]
            q = p["plans"][tag]
            initial = q["before"]
            for i, j in permutations(range(len(initial)), 2):
                c["pairs"] += 1
                c["self"] += initial[i] == initial[j]
                c["peer"] += q["forecast"][i][j] == initial[j]
            c["initial"] += len(set(initial)) == 1
            c["diff_preference"] += len(set(p["probs"])) > 1
        result[tag] = dict(c)
        for mode, field in [
            ("quiet", "before"),
            ("partial_b", "partial"),
            ("talk", "after"),
        ]:
            m = Counter()
            vec = []
            for r in rows:
                p = r["options"]
                use_b = False
                if p:
                    plan = p["plans"][tag]
                    use_b = plan[mode]
                    assert vote_majority(plan[field]) == use_b
                    m["unanimous"] += len(set(plan[field])) == 1
                    m["changed_kill"] += use_b != plan["quiet"]
                    m["b"] += use_b
                    m["changed_member"] += plan[field] != plan["before"]
                g = r["b" if use_b else "a"]
                m["hit"] += r["info"]["roles"][g["hunts"][0][2]] == "p"
                vec.append(1 - g["win"])
            outcomes[tag + "_" + mode] = vec
            result[tag][mode] = dict(m, mafia_wins=sum(vec))
    contrasts = [("b", "a")]
    for tag in ("private", "common"):
        for mode in ("partial_b", "talk"):
            contrasts.append((tag + "_" + mode, tag + "_quiet"))
    for mode in ("quiet", "partial_b", "talk"):
        contrasts.append(("common_" + mode, "private_" + mode))
    result["effects"] = {
        a + "-" + b: paired(outcomes[a], outcomes[b]) for a, b in contrasts
    }
    return result


def audit(rows):
    count = 0
    for r in rows:
        info = r["info"]
        roles = info["roles"]
        assert (roles[info["check"]] == "m") == info["hit"]
        assert (roles[info["victim"]] == "p") == info["dead"]
        for rate in CFG["noise_percent"]:
            for t in T:
                group = [get(r, rate, t, h) for h in H]
                assert all(
                    x["d1"] == group[0]["d1"] and x["flags"] == group[0]["flags"]
                    for x in group
                )
                for x in group:
                    assert x["hunts"][0][0] == 2
                    assert all(
                        roles[p] != "m" and (not pub or p in pub)
                        for d, m, p, pub in x["hunts"]
                    )
                    assert all(
                        roles[p] == "c" and a != b and p != b
                        for d, p, a, b in x["edits"]
                    )
                    assert all(
                        roles[int(p)] != "m" and (rate or roles[int(p)] == "p")
                        for p in x["flags"]
                    )
                    if not rate:
                        assert not x["edits"]
                    claims = x["claims"]
                    has_report = {d for d, slot, *_ in claims if slot == "last_words"}
                    # A later death can give last words after the regular claim.
                    for j, (d, slot, *_) in enumerate(claims):
                        if slot != "last_words" and d in has_report:
                            assert not any(
                                k == d and s == "last_words" for k, s, *_ in claims[:j]
                            )
                    count += 1
    return count


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert f["config"] == CFG
    for path, digest in f["assets"].items():
        assert ref.digest(Path(path)) == digest, path
    files = json.loads((root / "manifest.json").read_text())
    assert set(files) == {
        "fit.jsonl.gz",
        "test.jsonl.gz",
        "team.jsonl.gz",
        "selection.json",
    }
    for path, digest in files.items():
        assert ref.digest(root / path) == digest
    pin = json.loads((root / "selection.json").read_text())
    assert fit(root) == pin
    counts = {}
    for section in ["fit", "test"]:
        rows = read(root, section)
        counts[section] = dict(
            expanded=audit(rows),
            executions=sum(
                len(v) for r in rows for b in r["data"].values() for v in b.values()
            ),
        )
        if section == "fit":
            del rows
    reports = {
        str(rate): timing(rows, rate, pin[str(rate)]) for rate in CFG["noise_percent"]
    }
    return dict(
        samples=counts,
        plans=PLANS,
        hunters=H,
        timing=reports,
        team=coordination(read(root, "team")),
    )


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
