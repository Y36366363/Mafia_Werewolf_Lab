"""Describe where the original fallback placed the affected civilian votes."""
from collections import Counter
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "results/v59"


def audit(rows, night, opponent):
    groups = {"within_calls": Counter(), "outside_or_abstain": Counter()}
    for row in rows:
        arm = row["blocks"][night][opponent]
        if not arm["calls"]:
            continue
        old, new = arm["M0"], arm["M1"]
        votes = dict(old["ballots"])
        outside = [votes[p] for p in old["eligible"] if votes[p] not in arm["calls"]]
        counts = groups["outside_or_abstain" if outside else "within_calls"]
        counts["openings"] += 1
        counts["unanimous_M0"] += len({votes[p] for p in old["eligible"]}) == 1
        counts["affected_votes"] += len(old["eligible"])
        counts["other_targets"] += sum(v is not None for v in outside)
        counts["abstentions"] += outside.count(None)
        counts["win_to_loss"] += old["win"] > new["win"]
        counts["loss_to_win"] += old["win"] < new["win"]
        counts["net_wins"] += new["win"] - old["win"]
        counts["net_mafia_exits"] += (new["exit_role"] == "mafia") - (old["exit_role"] == "mafia")
        counts[f"{old['exit_role']}_to_{new['exit_role']}"] += 1
    return groups


if __name__ == "__main__":
    with gzip.open(ROOT / "openings.json.gz") as stream:
        rows = json.load(stream)
    print(json.dumps({
        night: {key: audit(rows, night, key) for key in arms}
        for night, arms in rows[0]["blocks"].items()
    }, indent=2))
