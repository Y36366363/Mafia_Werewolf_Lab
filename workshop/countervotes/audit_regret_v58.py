"""Post hoc fixed-rule regret from the two paired countervote archives."""
import gzip
import hashlib
from itertools import combinations
import json
from math import comb
from pathlib import Path

from mafia_lab.countervote_statistics_v51 import _contrast

HERE = Path(__file__).resolve().parent
BLOCKS = {"v56": "position", "v57": "uniform"}
RULES = {"N": "neutral", "B": "ballot_only", "P": "nomination_only", "M": "challenge"}
OPPONENTS = ("original", "nomination", "ballot", "combined")
PAIR_COUNT = len(BLOCKS) * len(OPPONENTS) * comb(len(RULES), 2)
# Two discordance probabilities per pair, two limits per probability.
TAIL_ALPHA = 0.05 / (4 * PAIR_COUNT)


def read_archive(version):
    folder = HERE / "results" / version
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected, name
    freeze = json.loads((folder / "freeze.json").read_text())
    config = freeze["config"]
    assert freeze["phase"] == "holdout" and config["night_two"] == BLOCKS[version]
    start = config["holdout"]["seed_start"]
    n = config["holdout"]["n"]
    summary = json.loads((folder / "summary.json").read_text())
    assert n == summary["n"] == manifest["openings"] == 8192
    with gzip.open(folder / "openings.json.gz") as stream:
        rows = json.load(stream)
    assert [row["seed"] for row in rows] == list(range(start, start + n))
    samples = {name: [] for name in OPPONENTS}
    for row in rows:
        assert row["arms"].keys() == samples.keys()
        for name, arm in row["arms"].items():
            wins = arm["wins"]
            assert wins.keys() == set(RULES.values()) and all(v in (0, 1) for v in wins.values())
            samples[name].append({label: wins[key] for label, key in RULES.items()})
    for name, games in samples.items():
        totals = {key: sum(g[label] for g in games) for label, key in RULES.items()}
        assert totals == summary["arms"][name]["wins"]
    return samples, manifest["files"]["openings.json.gz"], config["holdout"]


def summarize_script(games):
    wins = {r: sum(g[r] for g in games) for r in RULES}
    best = max(wins.values())
    pairs = {}
    # Each ordered comparison measures the advantage of switching away from r.
    bounds = {r: [(0.0, 0.0)] for r in RULES}
    for left, right in combinations(RULES, 2):
        contrast = _contrast([g[left] - g[right] for g in games], 1, TAIL_ALPHA)
        assert contrast["signed_sum"] == wins[left] - wins[right]
        lo, hi = [100 * x for x in contrast["ci_simultaneous"]]
        bounds[right].append((lo, hi))
        bounds[left].append((-hi, -lo))
        counts = contrast["histogram"]
        pairs[f"{left}-{right}"] = dict(
            left_only=counts["1"], right_only=counts["-1"], same_winner=counts["0"],
            difference_pp=100 * contrast["mean"], ci_pp=[lo, hi],
        )
    regret = {}
    for rule, intervals in bounds.items():
        gap = best - wins[rule]
        regret[rule] = dict(net_wins=gap, pp=100 * gap / len(games),
                            ci_pp=[max(limits) for limits in zip(*intervals)])
    return dict(wins=wins, best_rules=[r for r in RULES if wins[r] == best],
                pairs=pairs, regret=regret)


def summarize_block(samples):
    scripts = {name: summarize_script(games) for name, games in samples.items()}
    maxima = {}
    for rule in RULES:
        losses = {name: script["regret"][rule] for name, script in scripts.items()}
        worst = max(loss["net_wins"] for loss in losses.values())
        # The opponent attaining an interval endpoint may differ from the sample maximizer.
        maxima[rule] = dict(
            net_wins=worst, pp=max(loss["pp"] for loss in losses.values()),
            worst_scripts=[name for name, loss in losses.items() if loss["net_wins"] == worst],
            ci_pp=[max(loss["ci_pp"][i] for loss in losses.values()) for i in (0, 1)],
        )
    minimum = min(v["net_wins"] for v in maxima.values())
    return dict(
        scripts=scripts, maximum_regret=maxima,
        minimizers=[r for r in RULES if maxima[r]["net_wins"] == minimum],
        M_upper_below_lower={r: maxima["M"]["ci_pp"][1] < maxima[r]["ci_pp"][0]
                             for r in RULES if r != "M"},
    )


def audit():
    blocks = {}
    seen = set()
    for version, night in BLOCKS.items():
        samples, digest, holdout = read_archive(version)
        start = holdout["seed_start"]
        seeds = range(start, start + holdout["n"])
        assert seen.isdisjoint(seeds)
        seen.update(seeds)
        blocks[night] = dict(archive=version, openings_sha256=digest, holdout=holdout,
                             **summarize_block(samples))
    return dict(analysis="v58 exploratory fixed-rule minimax regret", rules=RULES,
                confidence=0.95, paired_comparisons=PAIR_COUNT,
                discordance_probabilities=2 * PAIR_COUNT, one_tail_alpha=TAIL_ALPHA,
                blocks=blocks)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to retain archive checks.")
    print(json.dumps(audit(), indent=2))
