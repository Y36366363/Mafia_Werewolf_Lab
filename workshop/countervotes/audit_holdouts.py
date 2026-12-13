"""Recompute the two primary effects and descriptive reversals from paired rows."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
N, B, P, M = "neutral", "ballot_only", "nomination_only", "challenge"


def shape(arm):
    choices = [k for k, n in arm["shapes"]["M"].items() if n]
    assert len(choices) == int(bool(arm["eligible"]))
    return choices[0] if choices else "ineligible"


def check(version):
    path = HERE / "results" / version
    for name, digest in json.loads((path / "manifest.json").read_text())["files"].items():
        assert hashlib.sha256((path / name).read_bytes()).hexdigest() == digest
    config = json.loads((path / "freeze.json").read_text())["config"]
    start = config["holdout"]["seed_start"]
    summary = json.loads((path / "summary.json").read_text())
    with gzip.open(path / "openings.json.gz") as stream:
        rows = json.load(stream)
    assert [r["seed"] for r in rows] == list(range(start, start + 8192))
    effects = {"delta_B": Counter(), "delta_P": Counter()}
    reversals = {"win_to_loss": Counter(), "loss_to_win": Counter()}
    for row in rows:
        arms = row["arms"]
        a, c = arms["ballot"], arms["combined"]
        def advantage(arm, other):
            return arm["wins"][M] - arm["wins"][other]
        effects["delta_B"][advantage(a, B) - advantage(c, B)] += 1
        effects["delta_P"][advantage(arms["nomination"], P) - advantage(arms["original"], P)] += 1
        change = a["wins"][M] - c["wins"][M]
        if change:
            direction = "win_to_loss" if change > 0 else "loss_to_win"
            reversals[direction][shape(a) + " -> " + shape(c)] += 1
            if shape(c) == "both":
                assert c["traces"][M] == c["traces"][N]
    for name, hist in effects.items():
        ref = summary["primary"][name]
        assert {str(i): hist[i] for i in range(-2, 3)} == ref["histogram"]
        assert sum(i * n for i, n in hist.items()) == ref["signed_sum"]
    rates = {}
    for name, arm in summary["arms"].items():
        games = [r["arms"][name] for r in rows]
        wins = {rule: sum(g["wins"][rule] for g in games) for rule in (N, B, P, M)}
        assert wins == arm["wins"]
        for label, rule in zip("BPM", (B, P, M)):
            gain = (wins[rule] - wins[N]) / len(rows)
            assert gain == arm["effects"][label + "_minus_N"]["mean"]
        rates[name] = dict(wins=wins, differing_M_P_traces=sum(
            g["traces"][M] != g["traces"][P] for g in games),
            differing_M_B_winners=sum(g["wins"][M] != g["wins"][B] for g in games))
    return dict(arms=rates, primary_histograms=effects, M_reversals=reversals)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O for archive checks.")
    print(json.dumps({v: check(v) for v in ("v56", "v57")}, indent=2, sort_keys=True))
