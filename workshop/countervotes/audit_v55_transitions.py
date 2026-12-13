"""Reconstruct Table 5 from the v55 archive and optionally replay winner changes.

Run from the repository root. Default mode uses only the standard library.
The post hoc groups use both arms and count a seed once, not once per voter.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "results" / "v55"
N, B, M = "neutral", "ballot_only", "challenge"


def shape(arm):
    """M evidence at eligible decisions on N's path, constant within an opening."""
    hist = arm["shapes"]["M"]
    states = [key for key, count in hist.items() if count]
    assert len(states) == int(arm["eligible"])
    assert sum(hist.values()) == arm["follows"][N][1]
    return states[0] if states else "ineligible"


def audit(rows):
    counts = defaultdict(Counter)
    losses = defaultdict(Counter)
    for row in rows:
        a, b = (row["arms"][name] for name in ("ballot", "combined"))
        before, after = shape(a), shape(b)
        if before == after:
            key = "ineligible in both" if before == "ineligible" else "unchanged, eligible"
        else:
            key = before + " -> " + after
        c = counts[key]
        c["openings"] += 1
        c["different_day2_exile"] += int(a["day2_exit"][M] != b["day2_exit"][M])
        for rule, name in ((N, "N"), (B, "B"), (M, "M")):
            diff = a["wins"][rule] - b["wins"][rule]
            c[name + "_win_to_loss"] += int(diff == 1)
            c[name + "_loss_to_win"] += int(diff == -1)
        if after == "both":
            assert not b["triggered"][M] and not b["changed"][M]
            assert b["traces"][M] == b["traces"][N]
        if a["wins"][M] > b["wins"][M]:
            assert a["day2_exit_role"][M] == "mafia"
            if before == "fake_only" and after == "both":
                assert a["triggered"][M]
                assert b["day2_exit_role"][M] == "police" and b["day2_exit"][M] in b["pair"]
            if before == "neither" and after == "real_only":
                assert a["traces"][M] == a["traces"][N] and b["triggered"][M]
            losses[key][b["day2_exit_role"][M]] += 1
    total = Counter()
    for c in counts.values():
        total.update(c)
    return dict(table_5=counts, all_openings=total, day2_roles_after_M_win_to_loss=losses)


def replay(rows):
    """Compare the actual M transcripts to the fallback in each changed pair."""
    sys.path.insert(0, str(HERE.parents[1] / "scripts"))
    import run_countervote_factorial_v55 as runner

    cfg = runner.load(ARCHIVE / "freeze.json")["config"]
    spec, q = runner.prior.setup(cfg)
    checked = 0
    for row in rows:
        arms = row["arms"]
        if arms["ballot"]["wins"][M] == arms["combined"]["wins"][M]:
            continue
        for name in ("ballot", "combined"):
            arm = arms[name]
            game = runner.play(spec, q, row["seed"], cfg["night_two"], name, M)
            assert game["trace"] == arm["traces"][M]
            assert game["win"] == arm["wins"][M] and game["exit"] == arm["day2_exit"][M]
            if shape(arm) in ("both", "neither"):
                baseline = runner.play(spec, q, row["seed"], cfg["night_two"], name, N)
                assert game["events"] == baseline["events"]
                assert baseline["trace"] == arm["traces"][N]
        checked += 1
    print(f"Verified {checked} paired winner changes", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable archive checks.")
    raw = (ARCHIVE / "openings.json.gz").read_bytes()
    manifest = json.loads((ARCHIVE / "manifest.json").read_text())
    assert hashlib.sha256(raw).hexdigest() == manifest["files"]["openings.json.gz"]
    rows = json.loads(gzip.decompress(raw))
    assert [r["seed"] for r in rows] == list(range(250000000, 250008192))
    report = audit(rows)
    if args.replay:
        replay(rows)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
