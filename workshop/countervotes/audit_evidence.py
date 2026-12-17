"""Read-only archive checks for the public-vote paper, including a sensitivity analysis.

Run with Python 3.12 and SciPy 1.16.3. The extra signed-tail family for the
selective intervention is exploratory. It does not change the frozen protocol.
"""
import gzip
import json
from collections import Counter
from hashlib import sha256
from math import isclose
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parent / "results"
TAILS = {51: 24, 54: 144, 55: 64, 59: 16, 60: 24}


def load(path):
    if path.suffix == ".gz":
        with gzip.open(path) as stream:
            return json.load(stream)
    return json.loads(path.read_text())


def interval(k, n, error):
    return binomtest(k, n).proportion_ci(1 - error, method="exact")


def signed(hist, m, family_size):
    n = sum(hist.values())
    lower = upper = 0.
    for j in range(1, m + 1):
        pos = interval(sum(v for k, v in hist.items() if k >= j), n, .05 / family_size)
        neg = interval(sum(v for k, v in hist.items() if k <= -j), n, .05 / family_size)
        lower += pos.low - neg.high
        upper += pos.high - neg.low
    return [max(-m, lower), min(m, upper)]


def compare(observed, expected):
    for a, b in zip(observed, expected, strict=True):
        assert isclose(a, b, abs_tol=1e-8), (observed, expected)


def audit_bounds(v, node, path=()):
    if not isinstance(node, dict):
        return 0
    if "thresholds" not in node:
        return sum(audit_bounds(v, val, path + (key,)) for key, val in node.items())
    family = TAILS.get(v)
    if v in (56, 57):
        family = {"primary": 8, "arms": 32, "attenuation": 36}[path[0]]
    hist = {int(k): count for k, count in node["histogram"].items()}
    m = max(hist)
    assert set(hist) == set(range(-m, m + 1))
    assert sum(hist.values()) == node["n"]
    assert sum(k * count for k, count in hist.items()) == node["signed_sum"]
    assert node["signed_sum"] / node["n"] == node["mean"]
    compare(signed(hist, m, family), node["ci_simultaneous"])
    return 1


def check_archives():
    audits = {}
    seeds = set()
    protected = None
    for v in (51, 52, 53, 54, 55, 56, 57, 59, 60):
        folder = ROOT / f"v{v}"
        for name, h in load(folder / "manifest.json")["files"].items():
            assert sha256((folder / name).read_bytes()).hexdigest() == h, (v, name)
        summary = load(folder / "summary.json")
        audits[v] = {"signed_intervals": audit_bounds(v, summary)}
        if v == 53:
            paths = load(folder / "paths.json.gz")
            assert [r["seed"] for r in paths] == protected
            audits[v]["reused_v51"] = len(paths)
            continue
        cfg = load(folder / "freeze.json")["config"]
        for phase in ("smoke", "holdout"):
            start = cfg[phase]["seed_start"]
            batch = range(start, start + cfg[phase]["n"])
            assert seeds.isdisjoint(batch), v
            seeds.update(batch)
        rows = load(folder / ("screen.json.gz" if v <= 52 else "openings.json.gz"))
        assert [r["seed"] for r in rows] == list(batch)
        audits[v]["openings"] = len(rows)
        if v == 51:
            protected = [r["original_neutral"]["seed"] for r in load(folder / "pairs.json.gz")]
            assert len(protected) == len(set(protected)) == 2712
        if v == 52:
            for arm in summary["opponents"].values():
                s = arm["survival"]
                assert (s["count"], s["n"]) == (0, 2720)
                compare(interval(0, s["n"], .05), s["ci95"])
                assert arm["paired_effects"] is None
        del rows
    return audits


def selective():
    rows = load(ROOT / "v60/openings.json.gz")
    summary = load(ROOT / "v60/summary.json")
    assert len(rows) == summary["n"] == 16384
    assert summary["logical_outcomes"] == 12 * len(rows)
    totals = Counter()
    results = {}
    for night in ("position", "uniform"):
        for opponent in ("ballot", "combined"):
            arms = [r["blocks"][night][opponent] for r in rows]
            counts = Counter()
            for a in arms:
                base, draw, rule = (a[k] for k in ("M0", "M1", "M2"))
                if not a["calls"]:
                    assert base == draw == rule
                    continue
                assert base["eligible"] == rule["eligible"] == draw["eligible"]
                old = dict(base["ballots"])
                flags = set()
                for decision in rule["decisions"]:
                    t = decision["ordinary"]
                    assert t == old[decision["player"]]
                    assert t in a["pair"]
                    flags.add(t in a["calls"])
                    totals["decisions"] += 1
                    totals["outside_calls"] += t not in a["calls"]
                    totals["changed_prefix"] += any(
                        p in old and old[p] != target for p, target in decision["visible"])
                assert len(flags) == 1
                use_draw = flags.pop()
                comparator = draw if use_draw else base
                assert comparator["trace"] == rule["trace"]
                assert comparator["win"] == rule["win"]
                counts["all_draw" if use_draw else "all_keep"] += 1
                counts["new_runoff"] += bool(rule["pk"] and not draw["pk"])
                counts["removed_runoff"] += bool(draw["pk"] and not rule["pk"])
                if rule["win"] != draw["win"]:
                    assert not use_draw
                    key = "gain" if rule["win"] else "loss"
                    counts[key] += 1
                    counts[key + "_new_runoff"] += bool(rule["pk"] and not draw["pk"])
            result = {"matched_openings": len(rows), "triggered_process": dict(counts)}
            if opponent == "combined":
                for other in ("M0", "M1"):
                    hist = Counter(a["M2"]["win"] - a[other]["win"] for a in arms)
                    g, l = hist[1], hist[-1]
                    record = summary["blocks"][night]["effects"][other]["combined"]
                    assert (record["gains"], record["losses"]) == (g, l)
                    d = interval(g + l, len(rows), .05 / 4 * .2)
                    p = interval(g, g + l, .05 / 4 * .8) if g + l else (0., 1.)
                    compare(d, record["discordance_ci"])
                    compare(p, record["conditional_gain_ci"])
                    corners = [x * (2*y - 1) for x in d for y in p]
                    primary = [min(corners), max(corners)]
                    compare(primary, record["ci_simultaneous"])
                    assert (primary[0] > 0) == record["improved"]
                    assert (g - l) / len(rows) == record["mean"]
                    # Separate exploratory family, four contrasts x two discordance probabilities.
                    bounds = signed(hist, 1, 8)
                    result["M2_minus_" + other] = dict(
                        gains=g, losses=l, pp=100*(g-l)/len(rows),
                        primary_pp=[100*x for x in primary],
                        signed_sensitivity_pp=[100*x for x in bounds],
                        unadjusted_paired_exact_p=binomtest(g, g+l).pvalue if g+l else 1.)
            results[night + "_" + opponent] = result
    results["totals"] = dict(totals)
    return results


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable verification.")
    print(json.dumps(dict(archives=check_archives(), selective=selective()), indent=2))
