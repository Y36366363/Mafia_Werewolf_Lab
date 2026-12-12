"""Reproduce additional manuscript statistics from the frozen v51--v55 archives.

Run from the repository root with PYTHONPATH=. as in the frozen protocols.
Add --replay-position to reproduce the optional challenge-shape audit.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from run_natural_countervotes_v54 import load, setup, play
from run_countervote_factorial_v55 import summarize
from mafia_lab.countervote_statistics_v51 import _contrast

ARCHIVE = ROOT / "workshop/countervotes/results"
OPPONENTS = ("original", "always")
RECEIVERS = ("ballot_only", "challenge")


def audit_openings(rows):
    modes = {}
    for mode in ("position", "influence", "default"):
        branch = [row["modes"][mode] for row in rows]
        changed = {i for i, g in enumerate(branch) if g["original"]["traces"] != g["always"]["traces"]}
        returned = {i for i, g in enumerate(branch)
                    if g["original"]["survives"] and g["always"]["survives"]
                    and g["original"]["pair"] == g["always"]["pair"]}
        sample = Counter((g["original"]["wins"]["neutral"], g["always"]["wins"]["neutral"])
                         for i, g in enumerate(branch) if i in changed)
        stages = {}
        for opponent in OPPONENTS:
            group = [g[opponent] for g in branch]
            stages[opponent] = {}
            for receiver in RECEIVERS:
                survivors = eligible = altered = gain = 0
                for g in group:
                    survived = bool(g["survives"] and g["reports"] == g["pair"])
                    differs = g["changed"][receiver]
                    d = g["wins"][receiver] - g["wins"]["neutral"]
                    same_trace = g["traces"][receiver] == g["traces"]["neutral"]
                    assert not differs or g["eligible"]
                    assert not g["eligible"] or survived
                    assert same_trace == (not differs)
                    assert not d or differs
                    survivors += survived
                    eligible += g["eligible"]
                    altered += differs
                    gain += d
                stages[opponent][receiver] = [len(group), survivors, eligible, altered, gain]
        modes[mode] = dict(stages=stages, changed=len(changed), common_return=len(returned),
                           changed_and_returned=len(changed & returned),
                           neutral_loss_to_win=sample[0, 1], neutral_win_to_loss=sample[1, 0])
        if mode == "position":
            position_changed = changed
        else:
            assert changed == position_changed
    return modes


def audit_protected(rows, paths):
    assert len(rows) == len(paths)
    outcomes = {}
    identical_police_to_mafia = {}
    for opponent in OPPONENTS:
        b, m = (f"{opponent}_{r}" for r in RECEIVERS)
        assert all(g[b]["seed"] == h["seed"] for g, h in zip(rows, paths, strict=True))
        identical_police_to_mafia[opponent] = {
            i for i, g in enumerate(rows) if (g[m]["role"], g[b]["role"]) == ("police", "mafia")
            and g[b]["win"] == g[m]["win"] == 0
        }
        assert all(g[b]["win"] == h["arms"][b]["win"] and g[m]["win"] == h["arms"][m]["win"]
                   for g, h in zip(rows, paths, strict=True))
        outcomes[opponent] = dict(
            exile_differs=sum(g[b]["exit"] != g[m]["exit"] for g in rows),
            winners_differ=sum(g[b]["win"] != g[m]["win"] for g in rows),
            police_to_mafia_both_lose=len(identical_police_to_mafia[opponent]),
        )
    assert identical_police_to_mafia["original"] == identical_police_to_mafia["always"]
    return outcomes


def audit_factorial(folder):
    cfg = load(folder / "freeze.json")["config"]
    rows = load(folder / "openings.json.gz")
    original = load(folder / "summary.json")
    assert summarize(rows, cfg) == original
    values = []
    for row in rows:
        arm = row["arms"]
        values.append((arm["ballot"]["wins"]["challenge"] - arm["ballot"]["wins"]["ballot_only"])
                      - (arm["combined"]["wins"]["challenge"] - arm["combined"]["wins"]["ballot_only"]))
    probabilities = original["probability_count"] + 4
    delta = _contrast(values, 2, .05 / (2 * probabilities))
    return dict(delta=delta, expanded_family_tail_probabilities=probabilities)


def challenge_counts(job):
    config, group = job
    spec, q = setup(config)
    counts = {o: Counter() for o in OPPONENTS}
    for row in group:
        for opponent in OPPONENTS:
            archived = row["modes"]["position"][opponent]
            if not archived["eligible"]:
                continue
            played = play(spec, q, row["seed"], "position", tuple(config["modes"]),
                          opponent, "neutral", details=True)
            assert played["trace"] == archived["traces"]["neutral"]
            assert len(played["comparisons"]) == archived["eligible_ballots"]
            for comparison in played["comparisons"]:
                for receiver, key in zip(RECEIVERS,
                                         ("ballot_only_challenges", "bundled_challenges"), strict=True):
                    challenges = tuple(seat for seat, targets in comparison[key].items() if targets)
                    if len(challenges) == 2:
                        result = "both"
                    elif challenges:
                        result = "only_" + played["roles"][challenges[0]]
                    else:
                        result = "none"
                    counts[opponent][receiver + "_" + result] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-position", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    rows = load(ARCHIVE / "v54/openings.json.gz")
    results = dict(natural=audit_openings(rows),
                   protected=audit_protected(load(ARCHIVE / "v51/pairs.json.gz"),
                                             load(ARCHIVE / "v53/paths.json.gz")),
                   factorial=audit_factorial(ARCHIVE / "v55"))
    if args.replay_position:
        cfg = load(ARCHIVE / "v54/freeze.json")["config"]
        wanted = [r for r in rows if any(arm["eligible"] for arm in r["modes"]["position"].values())]
        jobs = ((cfg, wanted[i:i+64]) for i in range(0, len(wanted), 64))
        totals = {o: Counter() for o in OPPONENTS}
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for group in pool.map(challenge_counts, jobs):
                for opponent, counts in group.items():
                    totals[opponent].update(counts)
        results["position_challenges_on_N"] = totals
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
