"""Independently check the v51 archive and its paired effect calculations."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "workshop/countervotes/results/v51"
VERIFIER = "scripts/verify_countervote_components_v51.py"
OPPONENTS = ("original", "always")
RECEIVERS = ("neutral", "ballot_only", "challenge")
COMPARISONS = {
    "ballot_only_minus_neutral": ("ballot_only", "neutral"),
    "bundled_minus_neutral": ("challenge", "neutral"),
    "bundled_minus_ballot_only": ("challenge", "ballot_only"),
}


def load(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as handle:
            return json.load(handle)
    return json.loads(path.read_text())


def check_hash(path, expected):
    assert sha256(path.read_bytes()).hexdigest() == expected, path


def check_contrast(differences, record, margin):
    counts = Counter(differences)
    n = len(differences)
    assert record["n"] == n
    assert record["signed_sum"] == sum(differences)
    assert record["mean"] == sum(differences) / n
    assert all(counts[int(k)] == value for k, value in record["histogram"].items())
    lower = upper = 0
    for key, row in record["thresholds"].items():
        k = int(key)
        positive = sum(d >= k for d in differences)
        negative = sum(d <= -k for d in differences)
        assert (row["positive"], row["negative"]) == (positive, negative)
        pos = binomtest(positive, n).proportion_ci(1 - 0.05 / 24, method="exact")
        neg = binomtest(negative, n).proportion_ci(1 - 0.05 / 24, method="exact")
        lower += pos.low - neg.high
        upper += pos.high - neg.low
    magnitude = len(record["thresholds"])
    bounds = (max(-magnitude, lower), min(magnitude, upper))
    assert all(math.isclose(a, b, abs_tol=1e-10) for a, b in
               zip(bounds, record["ci_simultaneous"], strict=True))
    return dict(
        ballot_only_noninferior=bounds[1] < margin,
        equivalent=bounds[0] > -margin and bounds[1] < margin,
        bundle_advantage_exceeds_margin=bounds[0] > margin,
    )


def check_outcomes(groups, outcomes):
    assert outcomes["probability_count"] == 24
    assert outcomes["equivalence_margin"] == 0.01
    for contrast, (treatment, control) in COMPARISONS.items():
        effects = {}
        for opponent in OPPONENTS:
            treated, untreated = f"{opponent}_{treatment}", f"{opponent}_{control}"
            effects[opponent] = [g[treated]["win"] - g[untreated]["win"] for g in groups]
            record = outcomes["effects"][opponent][contrast]
            interpretation = check_contrast(effects[opponent], record, outcomes["equivalence_margin"])
            if contrast == "bundled_minus_ballot_only":
                assert outcomes["replacement"][opponent] == interpretation
        interactions = [x - y for x, y in zip(effects["original"], effects["always"], strict=True)]
        check_contrast(interactions, outcomes["interactions"][contrast], outcomes["equivalence_margin"])


def verify(folder):
    manifest = load(folder / "manifest.json")
    for filename, expected in manifest["files"].items():
        check_hash(folder / filename, expected)
    freeze = load(folder / "freeze.json")
    for filename, expected in freeze["assets"].items():
        check_hash(folder / "source" / filename, expected)
        # Verification can be corrected independently of the frozen simulation.
        if filename != VERIFIER:
            check_hash(ROOT / filename, expected)
    for filename, expected in freeze["parents"].items():
        check_hash(ROOT / filename, expected)

    flow = load(folder / "screen.json.gz")
    groups = load(folder / "pairs.json.gz")
    summary = load(folder / "summary.json")
    seeds = freeze["config"][freeze["phase"]]
    assert [row["seed"] for row in flow] == list(range(seeds["seed_start"], seeds["seed_start"] + seeds["n"]))
    eligible = {row["seed"]: row["original"] for row in flow
                if row["original"] and row["original"] == row["always"] == row["protected"]}
    assert len(flow) == manifest["screened"]
    assert len(eligible) == len(groups) == manifest["qualified"] == summary["n"]
    assert len(groups) * 6 == manifest["games"]
    assert [group["original_neutral"]["seed"] for group in groups] == list(eligible)

    wins = Counter()
    counts = {f"{opponent}_{receiver}": Counter() for opponent in OPPONENTS for receiver in RECEIVERS}
    cases = load(folder / "cases.json.gz")
    index = {}
    for group in groups:
        seed = group["original_neutral"]["seed"]
        index[seed] = group
        opening = group["original_neutral"]["opening"]
        for opponent in OPPONENTS:
            reference = group[f"{opponent}_neutral"]
            for receiver in RECEIVERS:
                arm = f"{opponent}_{receiver}"
                row = group[arm]
                assert row["seed"] == seed and row["pair"] == eligible[seed]
                assert row["opening"] == opening and row["prefix"] == reference["prefix"]
                assert row["plan"] == reference["plan"] and row["night"] == reference["night"]
                assert row["win"] in (0, 1)
                if row["votes"] == reference["votes"]:
                    assert row["trace"] == reference["trace"]
                wins[arm] += row["win"]
                for cue in ("opportunity", "ballot_only", "bundled"):
                    assert sum(row["counts"].get(f"{cue}_{k}", 0) for k in range(3)) == row["counts"].get("eligible", 0)
                counts[arm].update(row["counts"])
        assert len(group) == 6

    for case in cases.values():
        for arm, row in case.items():
            assert all(row[key] == value for key, value in index[row["seed"]][arm].items())
    assert sum(map(len, cases.values())) == manifest["case_replays"]
    assert all(summary["arms"][arm]["wins"] == count for arm, count in wins.items())
    assert all(summary["arms"][arm]["counts"] == dict(+tally) for arm, tally in counts.items())
    check_outcomes(groups, summary["outcomes"])
    return dict(screened=len(flow), qualified=len(groups), games=manifest["games"],
                paired_contrasts=6, paired_interactions=3, case_replays=manifest["case_replays"], wins=wins)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", default=ARCHIVE)
    arguments = parser.parse_args()
    print(json.dumps(verify(arguments.archive), indent=2))
