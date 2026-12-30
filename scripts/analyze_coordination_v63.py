"""Read v63 matched archives and recompute all effects without running games."""

from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys
from scipy.stats import binomtest
from mafia_lab.countervote_statistics_v51 import _binomial_bounds
from scripts.run_coordination_v63 import CFG, digest

MAIN = (("R", "M2"), ("C", "M2"), ("RC", "R"), ("S", "I"), ("RS", "RI"), ("M2", "N"))


def effect(delta, primary=False):
    """Bound discordance and gain share separately. Do not assume independent arms."""
    n = len(delta)
    gain, loss = delta.count(1), delta.count(-1)
    count = gain + loss
    assert sum(map(abs, delta)) == count
    alpha = 1 - CFG["confidence"]
    rate = _binomial_bounds(count, n, alpha * 0.2 / 2)
    share = _binomial_bounds(gain, count, alpha * 0.8 / 2) if count else (0, 1)
    corners = [d * (2 * p - 1) for d in rate for p in share]
    result = dict(
        n=n,
        gain=gain,
        loss=loss,
        delta=sum(delta) / n,
        ci95=[min(corners), max(corners)],
    )
    if primary:
        p = binomtest(gain, count).pvalue if count else 1.0
        result.update(p=p, bonferroni=min(1.0, len(CFG["night"]) * len(MAIN) * p))
    return result


def get(row, key):
    return row["data"][row["alias"].get(key, key)]


def pass_stats(rows, basic):
    def arms(row):
        if basic:
            return row["basic"]
        return {
            key: get(row, "position_combined_" + ("M2" if key == "mix" else key))
            for key in ("old", "old_attack", "mix", "attack")
        }

    groups = [arms(row) for row in rows]
    summary = {}
    for key in groups[0]:
        games = [g[key] for g in groups]
        eligible = [(r, g) for r, g in zip(rows, games) if g["n2"] is not None]
        if "attack" in key:
            assert all(not g["options"] or g["n2"] in g["options"] for _, g in eligible)
        summary[key] = dict(
            wins=sum(g["win"] for g in games),
            reached=len(eligible),
            hit=sum(r["roles"][g["n2"]] == "p" for r, g in eligible),
            available=sum(bool(g["options"]) for _, g in eligible),
            pass_seats=sum(len(g["options"]) for _, g in eligible),
            pass_police=sum(
                r["roles"][p] == "p" for r, g in eligible for p in g["options"]
            ),
        )
    for a, b in (("attack", "old_attack"), ("attack", "mix"), ("old_attack", "old")):
        summary[a + "-" + b] = effect([g[a]["win"] - g[b]["win"] for g in groups])
    assert all(g["old"]["win"] == g["mix"]["win"] for g in groups)
    return summary


def team_split(game):
    by_round = defaultdict(set)
    for d, pk, p, t in game["team"]:
        by_round[(d, pk)].add(t)
    return any(len(v) > 1 for v in by_round.values())


def summarize_block(rows, board, night, op):
    prefix = night + "_" + op + "_"
    keys = ["M2", "M0", "N"]
    if op != "ballot":
        keys += ["R", "C", "RC"]
    if op == "combined":
        keys += ["I", "S", "RI", "RS"]
    arms = {key: [get(row, prefix + key) for row in rows] for key in keys}
    stats = {}
    for key, games in arms.items():
        stats[key] = dict(
            wins=sum(g["win"] for g in games),
            at_night2=sum(g["n2"] is not None for g in games),
            pair=sum(g["pair"] for g in games),
            compare=sum(bool(g["compare"]) for g in games),
            single=sum(bool(g["single"]) for g in games),
            double=sum(bool(g["double"]) for g in games),
            multi=sum(len(g["draws"]) >= 2 for g in games),
            draws_split=sum(len({bit for p, bit in g["draws"]}) > 1 for g in games),
            fallback=sum(bool(g["team"]) for g in games),
            fallback_split=sum(map(team_split, games)),
            votes_changed_by_reveal=sum(bool(g["redirect"]) for g in games),
            kills_changed_by_reveal=sum(bool(g["retarget"]) for g in games),
            counter=sum(bool(g["counter"]) for g in games),
        )
        if key in ("C", "RC"):
            assert stats[key]["draws_split"] == 0
        if key in ("S", "RS"):
            assert stats[key]["fallback_split"] == 0
    contrasts = {}
    for a, b in MAIN + (
        ("M0", "N"),
        ("M2", "M0"),
        ("RC", "C"),
        ("RI", "I"),
        ("RS", "S"),
    ):
        if a not in arms:
            continue
        primary = board == "448" and op == "combined" and (a, b) in MAIN
        pairs = list(zip(arms[a], arms[b], strict=True))
        d = [x["win"] - y["win"] for x, y in pairs]
        rec = effect(d, primary)
        for day in [0, 1]:
            rec[f"day{day+1}_vote_changes"] = sum(
                x["ballots"][day] != y["ballots"][day] for x, y in pairs
            )
            rec[f"day{day+1}_exit_changes"] = sum(
                x["exiles"][day] != y["exiles"][day] for x, y in pairs
            )
        rec["examples"] = {
            str(sign): next((r["seed"] for r, z in zip(rows, d) if z == sign), None)
            for sign in (1, -1)
        }
        contrasts[a + "-" + b] = rec
    interactions = {}
    for name, a, b in (("civilian", "RC-R", "C-M2"), ("mafia", "RS-RI", "S-I")):
        if a in contrasts:
            interactions[name] = contrasts[a]["delta"] - contrasts[b]["delta"]
    return dict(arms=stats, contrasts=contrasts, interactions=interactions)


def summarize(board, rows):
    assert len(rows) == CFG["n"]
    for i, row in enumerate(rows):
        assert row["seed"] == CFG["boards"][board] + i
        assert [row["roles"].count(c) for c in "pmc"] == list(map(int, board))
        assert len(row["data"]) + len(row["alias"]) == 41
        assert not (row["data"].keys() & row["alias"].keys())
        assert set(row["alias"].values()) <= row["data"].keys()
        for game in row["data"].values():
            for votes in game["ballots"]:
                assert len(dict(votes)) == len(votes)
                assert all(t is None or (p != t and t in dict(votes)) for p, t in votes)
    counts = Counter()
    for row in rows:
        for p, k in get(row, "position_combined_M2")["labels"]:
            counts[row["roles"][p] + "_" + k] += 1
    return dict(
        openings=len(rows),
        games=sum(len(r["data"]) + 4 for r in rows),
        logical=45 * len(rows),
        labels=counts,
        basic=pass_stats(rows, True),
        strong=pass_stats(rows, False),
        blocks={
            n + "_" + op: summarize_block(rows, board, n, op)
            for n in CFG["night"]
            for op in CFG["opponents"]
        },
    )


def read(root, board):
    with gzip.open(root / (board + ".jsonl.gz"), "rt") as stream:
        return list(map(json.loads, stream))


def analyze(root):
    frozen = json.loads((root / "freeze.json").read_text())
    assert frozen["config"] == CFG
    assert all(digest(Path(p)) == h for p, h in frozen["assets"].items())
    manifest = json.loads((root / "manifest.json").read_text())
    assert set(manifest) == {b + ".jsonl.gz" for b in CFG["boards"]}
    assert all(digest(root / name) == value for name, value in manifest.items())
    return {b: summarize(b, read(root, b)) for b in CFG["boards"]}


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
