"""Check all raw rows and replay the direct v63 controls and unaliased v64 fixtures."""

import json
from pathlib import Path
import sys

from scripts.analyze_mechanisms_v64 import analyze, get, read
from scripts.diagnostics_v64 import inspect
from scripts.run_mechanisms_v64 import CFG, game, one, ref


def verify(root):
    d = analyze(root)
    assert d == json.loads((root / "summary.json").read_text())
    result = dict(historical=0, unaliased=0, team_assignments=0, seeds={}, checksums={})
    for b in CFG["boards"]:
        rows = read(root, b)
        assert inspect(rows) == json.loads((root / "diagnostics.json").read_text())[b]
        result["seeds"][b] = []
        for idx in (0, len(rows) // 2, len(rows) - 1):
            r = rows[idx]
            seed = r["seed"]
            result["seeds"][b].append(seed)
            full = json.loads(json.dumps(one(b, seed, full=True)))
            assert full["roles"] == r["roles"] and full["plans"] == r["plans"]
            for key, v in full["data"].items():
                assert v == get(r, key), (b, idx, key)
                result["unaliased"] += 1
            for night in CFG["nights"]:
                for rev in (False, True):
                    old = ref.run_game(
                        b, seed, night, "combined", trace=True, reveal=rev
                    )[0]
                    new = game(
                        b,
                        seed,
                        night=night,
                        disclosure="both" if rev else "none",
                        trace=True,
                    )[0]
                    assert new == old
                    result["historical"] += 1
        for r in rows:
            p = r["plans"]
            base = get(r, "position-combined-M2")
            if p:
                assert p["a"] == base["n2"] and p["b"] == get(r, "alternate")["n2"]
                assert len(p["team"]) >= 2 and p["a"] != p["b"]
                assert len(p["forecasts"]) == len(p["team"]) * (len(p["team"]) - 1)
                assert all(r["roles"][s] == "m" for s in p["team"])
                assert r["roles"][p["b"]] == "p"
                assert get(r, "alternate")["votes"][0] == base["votes"][0]
            for name in CFG["team"]:
                if p:
                    votes = p["common" if name == "shared" else "private"]
                    choose = (
                        votes[0]
                        if name == "captain"
                        else (
                            max(votes)
                            if name == "talk"
                            else int(sum(votes) + votes[0] * 0.25 > len(votes) / 2)
                        )
                    )
                    assert p["choices"][name] == choose
                    assert get(r, "team-" + name)["n2"] == p["b" if choose else "a"]
                else:
                    assert get(r, "team-" + name) == base
                result["team_assignments"] += 1
            for a, k in (
                ("position-combined-M2", "start-lottery"),
                ("start-random_kill", "start-both"),
            ):
                left, right = get(r, a), get(r, k)
                assert left["n1"] == right["n1"] and left["pool"] == right["pool"]
                assert {p: t for p, t in left["votes"][0]} | {
                    p: t for p, old, t in right["changes"]
                } == dict(right["votes"][0])
                for p, old, t in right["changes"]:
                    assert r["roles"][p] == "c" and any(
                        v == p and v0 == old and t in pool
                        for v, pool, v0 in right["pool"]
                    )
    for p in [
        Path("scripts/analyze_mechanisms_v64.py"),
        Path("scripts/analyze_coordination_v63.py"),
        Path("tests/test_mechanisms_v64.py"),
        Path("scripts/verify_mechanisms_v64.py"),
        Path("scripts/diagnostics_v64.py"),
        root / "diagnostics.json",
        root / "summary.json",
        root / "manifest.json",
    ]:
        result["checksums"][str(p)] = ref.digest(p)
    return result


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
