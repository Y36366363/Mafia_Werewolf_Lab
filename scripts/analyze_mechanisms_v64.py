"""Recompute paired endpoint contrasts, selection paths and night-team scores."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
import json
from math import comb
from pathlib import Path
from statistics import mean
import sys

from mafia_lab.strategies_v16 import kill_probability
from mafia_lab.simulation import decision_rng
from scripts.analyze_coordination_v63 import effect, get, read
from scripts.run_mechanisms_v64 import CFG, ref


def geometry(board):
    """Fix victim at 0 by rotation, weight each non-victim team by its kill probability."""
    k = int(board[0])
    n = 4 * k
    result = {}
    for mode in ("safe_late", "random"):
        freq = Counter()
        for team in combinations(range(1, n), k):
            w = kill_probability(n, 1, 0, frozenset(team), mode)
            after = sum(i not in team for i in range(team[0] + 1, n))
            freq[after] += w
        total = sum(freq.values())
        assert total == Fraction(comb(n, k), n)
        result[mode] = dict(
            no_reply=str(freq[0] / total),
            after={str(a): float(w / total) for a, w in sorted(freq.items())},
        )
    return result


def path_stats(rows, key):
    paths = defaultdict(Counter)
    total = Counter()
    for r in rows:
        g = get(r, key)
        total["changed"] += bool(g["changes"])
        total["eligible"] += bool(g["pool"])
        total["counter"] += bool(g["counters"])
        total["forced_selective"] += bool(g["forced"])
        if not g["path"]:
            continue
        (p, officer, pt), (m, liar, mt) = g["path"]["p"], g["path"]["m"]
        c = paths[p + "_" + m]
        e = g["exiles"][0]
        c["start"] += 1
        c["exile_p"] += e == officer
        c["exile_m"] += e == liar
        c["exile_fake_target"] += e == mt and mt not in {liar, officer}
        c["exile_real_target"] += e == pt and pt not in {liar, officer}
        c["pk_or_tie"] += e is None
        c["enter"] += g["enter"]
        c["pair"] += g["pair"]
        c["compare"] += bool(g["compare"])
        assert int(bool(g["compare"])) <= int(g["pair"]) <= int(g["enter"])
        for a, t in g["votes"][0]:
            if r["roles"][a] == "c":
                c["civilian"] += 1
                c["c_to_p"] += t == officer
                c["c_to_m"] += t == liar
                c["c_to_fake_target"] += t == mt and mt not in {liar, officer}
        if (p == "match") != (m == "match"):
            total["single_day1"] += 1
            total["correct_day1"] += m == "match"
            for stage in ("enter", "pair", "compare"):
                if g[stage]:
                    total[stage] += 1
                    total[stage + "_ok"] += m == "match"
            if g["compare"]:
                assert g["single"] == (officer if m == "match" else liar)
                total["context_ok"] += (
                    (p in ("clear", "rival"))
                    if m == "match"
                    else (m not in ("clear", "rival"))
                )
    return dict(total=total, paths=dict(sorted(paths.items())))


def team_stats(rows):
    stats = Counter()
    for r in rows:
        p = r["plans"]
        if not p:
            continue
        stats["eligible"] += 1
        stats["different_preferences"] += len(set(p["prefs"])) > 1
        stats["b_officer"] += r["roles"][p["b"]] == "p"
        stats["a_officer"] += r["roles"][p["a"]] == "p"
        stats["b_better_for_mafia"] += (
            get(r, "alternate")["win"] < get(r, "position-combined-M2")["win"]
        )
        stats["a_better_for_mafia"] += (
            get(r, "alternate")["win"] > get(r, "position-combined-M2")["win"]
        )
        for tag, v in p["choices"].items():
            stats[tag + "_b"] += v
        # Raw forecasts store the private arm's own-uniform prediction.
        # For the shared arm every forecaster observes the captain's uniform.
        draws = [
            decision_rng(r["seed"], 1, "v64_private", seat).random()
            for seat in p["team"]
        ]
        for source in ("private", "common"):
            v = p[source]
            stats[source + "_split"] += len(set(v)) > 1
            scores = defaultdict(list)
            for i, j, reused, q in p["forecasts"]:
                assert i != j and q == p["prefs"][j]
                scores["projection"].append(v[i] == v[j])
                scores["mode"].append(int(q >= 0.5) == v[j])
                scores["brier"].append((q - v[j]) ** 2)
                assert reused == int(draws[i] < q)
                forecast = reused if source == "private" else int(draws[0] < q)
                scores["view"].append(forecast == v[j])
                if source == "common":
                    assert forecast == v[j]
            for k, values in scores.items():
                stats[source + "_" + k] += mean(values)
    for k in list(stats):
        if k.endswith(("_projection", "_mode", "_brier", "_view")):
            stats[k] /= stats["eligible"]
    return stats


def summarize(board, rows):
    n = CFG["n"]
    assert len(rows) == n
    for i, r in enumerate(rows):
        assert r["seed"] == CFG["boards"][board] + i
        assert [r["roles"].count(t) for t in "pmc"] == list(map(int, board))
        assert len(r["data"]) + len(r["alias"]) == 43 + int(bool(r["plans"]))
        assert set(r["alias"].values()) <= r["data"].keys()
        for g in r["data"].values():
            for votes in g["votes"]:
                alive = dict(votes)
                assert len(alive) == len(votes)
                assert all(t is None or (t != p and t in alive) for p, t in votes)
            if g["n2"] is not None:
                assert r["roles"][g["n2"]] != "m"
        for night in CFG["nights"]:
            assert get(r, night + "-mafia")["v"] == get(r, night + "-good")["k"] == 0
            assert (
                get(r, night + "-mafia")["votes"]
                == get(r, night + "-combined-M2")["votes"]
            )
            for op in CFG["opponents"]:
                prefix = night + "-" + op + "-"
                h = get(r, prefix + "M2")
                for rec in CFG["receivers"][1:]:
                    g = get(r, prefix + rec)
                    assert g["votes"][0] == h["votes"][0] and g["n2"] == h["n2"]
                    if rec != "N" and h["single"] is None:
                        assert g == h
    results = dict(
        openings=n,
        executions=sum(len(r["data"]) for r in rows),
        geometry=geometry(board),
        paths={},
        arms={},
        contrasts={},
        interaction={},
        team=team_stats(rows),
    )

    def arm(key):
        games = [get(r, key) for r in rows]
        results["arms"][key] = dict(
            wins=sum(g["win"] for g in games),
            reached=sum(g["n2"] is not None for g in games),
            hits=sum(
                g["n2"] is not None and r["roles"][g["n2"]] == "p"
                for r, g in zip(rows, games)
            ),
            votes=sum(bool(g["v"]) for g in games),
            kills=sum(bool(g["k"]) for g in games),
        )

    def contrast(tag, a, b):
        pairs = [(get(r, a), get(r, b)) for r in rows]
        delta = [x["win"] - y["win"] for x, y in pairs]
        primary = board + "-" + tag in CFG["primary"]
        e = effect(delta, primary)
        if primary:
            e["bonferroni"] = min(1, e["p"] * len(CFG["primary"]))
        e.update(
            target_changes=sum(x["n2"] != y["n2"] for x, y in pairs),
            vote_changes=sum(x["votes"][1] != y["votes"][1] for x, y in pairs),
            exit_changes=sum(x["exiles"][1] != y["exiles"][1] for x, y in pairs),
            examples=[
                next((r["seed"] for r, d in zip(rows, delta) if d == s), None)
                for s in (1, -1)
            ],
        )
        results["contrasts"][tag] = e

    for night in CFG["nights"]:
        base = night + "-combined-M2"
        for op in CFG["opponents"]:
            prefix = night + "-" + op + "-"
            results["paths"][prefix + "M2"] = path_stats(rows, prefix + "M2")
            for rec in CFG["receivers"]:
                arm(prefix + rec)
                for control in ("M2", "N"):
                    if rec != control:
                        name = (
                            (night + "-" if op == "combined" else prefix)
                            + rec
                            + "-"
                            + control
                        )
                        contrast(name, prefix + rec, prefix + control)
        for rev in CFG["disclosures"]:
            key = night + "-" + rev
            arm(key)
            contrast(key + "-M2", key, base)
        for rev in ("good", "mafia"):
            contrast(night + "-both-" + rev, night + "-both", night + "-" + rev)
        results["interaction"][night] = mean(
            get(r, night + "-both")["win"]
            - get(r, night + "-good")["win"]
            - get(r, night + "-mafia")["win"]
            + get(r, base)["win"]
            for r in rows
        )
    for start in CFG["openings"]:
        key = "start-" + start
        arm(key)
        results["paths"][key] = path_stats(rows, key)
        contrast(key + "-M2", key, "position-combined-M2")
    for name in CFG["team"]:
        arm("team-" + name)
        contrast("team-" + name + "-M2", "team-" + name, "position-combined-M2")
    for a, b in (
        ("shared", "independent"),
        ("talk", "independent"),
        ("independent", "captain"),
    ):
        contrast("team-" + a + "-" + b, "team-" + a, "team-" + b)
    return results


def analyze(root):
    frozen = json.loads((root / "freeze.json").read_text())
    assert frozen["config"] == CFG
    for p, h in frozen["assets"].items():
        assert ref.digest(Path(p)) == h, p
    manifest = json.loads((root / "manifest.json").read_text())
    assert set(manifest) == {b + ".jsonl.gz" for b in CFG["boards"]}
    for p, h in manifest.items():
        assert ref.digest(root / p) == h
    result = {b: summarize(b, read(root, b)) for b in CFG["boards"]}
    assert sorted(
        b + "-" + k
        for b, v in result.items()
        for k, x in v["contrasts"].items()
        if "p" in x
    ) == sorted(CFG["primary"])
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
