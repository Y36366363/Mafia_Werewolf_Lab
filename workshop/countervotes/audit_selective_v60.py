"""Cross-check the v60 decisions and intervals directly from paired opening rows."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from random import Random

from scipy.stats import binomtest


def exact(count, n, error):
    return binomtest(count, n).proportion_ci(1 - error) if n else (0, 1)


def verify_interval(differences, reference, primary=False):
    n = len(differences)
    assert reference["mean"] == sum(differences) / n
    if primary:
        wins, losses = differences.count(1), differences.count(-1)
        assert (wins, losses) == (reference["gains"], reference["losses"])
        total = wins + losses
        rate = exact(total, n, 0.0025)
        share = exact(wins, total, 0.01)
        corners = [d * (2 * p - 1) for d in rate for p in share]
        lo, hi = min(corners), max(corners)
    else:
        lo, hi = 0., 0.
        for threshold in range(1, len(reference["thresholds"]) + 1):
            high = exact(sum(x >= threshold for x in differences), n, 0.05 / 24)
            low = exact(sum(x <= -threshold for x in differences), n, 0.05 / 24)
            lo += high[0] - low[1]
            hi += high[1] - low[0]
    lower, upper = reference["ci_simultaneous"]
    assert abs(lo - lower) < 1e-8 and abs(hi - upper) < 1e-8


def check_decisions(seed, arm, counts):
    calls = arm["calls"]
    if not calls:
        assert arm["M0"] == arm["M1"] == arm["M2"]
        return
    old = dict(arm["M0"]["ballots"])
    actual = arm["M2"]["first_votes"]
    for record in arm["M2"]["decisions"]:
        actor = record["player"]
        ordinary = record["ordinary"]
        visible = record["visible"]
        assert actual[:len(visible)] == visible
        voter, target = actual[len(visible)]
        assert voter == actor
        counts["checked_decisions"] += 1
        counts["baseline_targets_claimant"] += ordinary in arm["pair"]
        counts["saw_changed_civilian_vote"] += any(p in old and old[p] != t for p, t in visible)
        counts["different_local_baseline"] += old[actor] != ordinary
        if ordinary in calls:
            key = f"{seed}/2/v59_individual_fallback/{actor}".encode()
            index = Random(int.from_bytes(sha256(key).digest()[:8], "big")).randrange(2)
            assert record["draw"] == index and target == calls[index]
            counts["randomized"] += 1
        else:
            assert record["draw"] is None and target == ordinary
            counts["kept_outside"] += 1
            counts["outside_targets_claimant"] += ordinary in arm["pair"]
    # Exploratory description of Day 2 runoffs among terminal reversals.
    previous = arm["M1"]
    selective = arm["M2"]
    if previous["win"] != selective["win"]:
        direction = "gain" if selective["win"] else "loss"
        counts[direction + "_vs_M1"] += 1
        counts[direction + "_with_M2_runoff"] += selective["pk"]
        counts[direction + "_new_runoff"] += selective["pk"] and not previous["pk"]
    counts["same_trace_M0"] += arm["M2"]["trace"] == arm["M0"]["trace"]
    counts["same_trace_M1"] += arm["M2"]["trace"] == arm["M1"]["trace"]
    counts["neither_trace"] += all(arm["M2"]["trace"] != arm[k]["trace"] for k in ("M0", "M1"))


def audit(folder):
    with gzip.open(folder / "openings.json.gz") as stream:
        rows = json.load(stream)
    summary = json.loads((folder / "summary.json").read_text())
    result = {}
    for night, block in summary["blocks"].items():
        result[night] = {}
        for script, stats in block["process"].items():
            counts = Counter()
            arms = [r["blocks"][night][script] for r in rows]
            for row, arm in zip(rows, arms, strict=True):
                check_decisions(row["seed"], arm, counts)
            assert counts["checked_decisions"] == stats["M2"]["voters"]
            assert counts["randomized"] == stats["live_choices"]["randomized"]
            for key in ("M0", "M1", "M2"):
                assert sum(a[key]["win"] for a in arms) == stats[key]["wins"]
                splits = 0
                for arm in arms:
                    if arm["calls"]:
                        votes = dict(arm[key]["ballots"])
                        selected = {votes[p] for p in arm[key]["eligible"]}
                        splits += len(selected.intersection(arm["calls"])) == 2
                assert splits == stats[key]["splits"]
            result[night][script] = counts
        for comparator, effects in block["effects"].items():
            values = {}
            for script in ("ballot", "combined"):
                arms = [r["blocks"][night][script] for r in rows]
                values[script] = [a["M2"]["win"] - a[comparator]["win"] for a in arms]
                verify_interval(values[script], effects[script], script == "combined")
            interaction = [c - b for c, b in zip(values["combined"], values["ballot"], strict=True)]
            verify_interval(interaction, effects["D"])
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to retain audit checks.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).parent / "results/v60")
    print(json.dumps(audit(parser.parse_args().folder), indent=2))
