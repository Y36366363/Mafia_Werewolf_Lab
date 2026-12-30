"""Check extended table-size and communication archives independently of timing."""

from collections import Counter
from pathlib import Path
import sys
import json

from scripts.run_extensions_v65 import SPEC, ref, vote_majority
from scripts.analyze_coordination_v63 import read, effect


def bound(rows, k):
    stats = Counter()
    for r in rows:
        roles = r["roles"]
        assert [roles.count(t) for t in "pmc"] == [k, k, 2 * k]
        stats["wins"] += r["win"]
        if not r["path"]:
            continue
        p, officer, clear = r["path"]["p"]
        m, liar, hit = r["path"]["m"]
        if (p == "match") != (m == "match") and r["compare"]:
            stats["compare"] += 1
            stats["correct"] += m == "match"
        if p != "clear" or m != "match" or clear == hit:
            continue
        votes = dict(r["ballots"])
        if (
            roles[hit] != "c"
            or roles[r["n1"]] != "c"
            or any(roles[v] == "m" and t == hit for v, t in votes.items())
        ):
            continue
        stats["n"] += 1
        defenders = {v for v in votes if roles[v] == "p"} | {hit}
        others = {v for v in votes if roles[v] == "c" and v != hit}
        assert len(defenders) == k + 1 and len(others) == 2 * k - 2
        assert all(votes[v] == liar for v in defenders)
        count = sum(v == liar for v in votes.values())
        yes = sum(v == hit for v in votes.values())
        assert yes <= 2 * k - 2 and count >= k + 1 and yes - count <= k - 3
        stats["above"] += yes > count
        stats["same"] += yes == count
        stats["exiled"] += r["exile"] == hit
        stats["at_bound"] += yes - count == k - 3
    return stats


def team(rows):
    counts = Counter()
    outcomes = {
        key: []
        for key in (
            "a",
            "b",
            "private_quiet",
            "private_talk",
            "common_quiet",
            "common_talk",
        )
    }
    for r in rows:
        p = r["options"]
        if p:
            counts["n"] += 1
            assert (
                r["roles"][p["a"]] != "m"
                and r["roles"][p["b"]] != "m"
                and p["a"] != p["b"]
            )
            for x in ("a", "b"):
                counts[x + "_hit"] += r["roles"][p[x]] == "p"
            counts["distinct"] += len(set(p["probs"])) > 1
        for tag in outcomes:
            v = r["a"]
            if tag in ("a", "b"):
                v = r[tag]
            elif p:
                src, mode = tag.split("_")
                plan = p["plans"][src]
                if mode == "quiet":
                    counts[src + "_split"] += len(set(plan["before"])) > 1
                assert plan[mode] == vote_majority(
                    plan["after" if mode == "talk" else "before"]
                )
                counts[tag + "_b"] += plan[mode]
                if plan[mode]:
                    v = r["b"]
            outcomes[tag].append(v)
    results = {}
    for a, b in [
        ("private_talk", "private_quiet"),
        ("common_talk", "common_quiet"),
        ("common_quiet", "private_quiet"),
        ("common_talk", "private_talk"),
        ("b", "a"),
    ]:
        results[a + "-" + b] = effect([x - y for x, y in zip(outcomes[a], outcomes[b])])
    return dict(
        counts=counts, wins={k: sum(v) for k, v in outcomes.items()}, effects=results
    )


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert f["config"] == SPEC
    for p, h in f["assets"].items():
        assert ref.digest(Path(p)) == h, p
    manifest = json.loads((root / "manifest.json").read_text())
    results = {}
    for tag, config in {**SPEC["large"], "team": SPEC["team"]}.items():
        key = tag + ".jsonl.gz"
        assert ref.digest(root / key) == manifest[key]
        start, n = config[-2:]
        rows = read(root, tag)
        assert [r["seed"] for r in rows] == list(range(start, start + n))
        results[tag] = team(rows) if tag == "team" else bound(rows, config[0])
    return results


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
