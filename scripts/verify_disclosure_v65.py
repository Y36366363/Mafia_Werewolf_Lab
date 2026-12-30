"""Offline-only verification for main sample, independent follow-up and extensions."""

from pathlib import Path
import json

from scripts import analyze_disclosure_v65 as main
from scripts import analyze_extensions_v65 as extra
from scripts import continuation_v65 as follow
from scripts import peer_pilot_v65 as pilot
from scripts.run_disclosure_v65 import CFG, ref, one, play
from scripts.run_extensions_v65 import (
    team_game,
    large,
    seat_scores,
    strategies_v16,
    patch,
)


def clean(x):
    return json.loads(json.dumps(x))


def verify():
    root = Path("results/v65")
    ext = Path("results/v65_extensions")
    followup = Path("results/v65_followup")
    result = dict(
        primary_paths=0,
        position_parity=0,
        extension_paths=0,
        followup_paths=0,
        live_requests=0,
    )
    assert main.analyze(root) == json.loads((root / "summary.json").read_text())
    for b, (start, n) in CFG["boards"].items():
        rows = main.read(root, b)
        for i in [0, n // 2, n - 1]:
            r = rows[i]
            full = clean(one(b, r["seed"], full=True))
            assert r["roles"] == full["roles"] and r["first"] == full["first"]
            for key, record in full["data"].items():
                assert main.get(r, key) == record, (b, i, key)
                result["primary_paths"] += 1
            x = play(b, r["seed"], "legacy", "position", trace=True)[0]
            y = ref.run_game(b, r["seed"], "position", "combined", trace=True)[0]
            assert x == y
            result["position_parity"] += 1
    assert extra.analyze(ext) == json.loads((ext / "summary.json").read_text())
    for k in (5, 6):
        rows = main.read(ext, f"{k}{k}{2*k}")
        with patch.object(strategies_v16, "seat_scores", seat_scores):
            for r in [rows[0], rows[-1]]:
                assert r == clean(large(k, r["seed"]))
                result["extension_paths"] += 1
    rows = main.read(ext, "team")
    for r in [rows[0], rows[-1]]:
        assert r == clean(team_game(r["seed"]))
        result["extension_paths"] += 1
    frozen = json.loads((followup / "freeze.json").read_text())
    assert frozen["n"] == follow.N and frozen["begin"] == follow.BEGIN
    for p, h in frozen["assets"].items():
        assert ref.digest(Path(p)) == h, p
    assert (
        ref.digest(followup / "448.jsonl.gz")
        == json.loads((followup / "manifest.json").read_text())["448.jsonl.gz"]
    )
    rows = main.read(followup, "448")
    assert follow.analyze(rows) == json.loads((followup / "summary.json").read_text())
    for r in [rows[0], rows[len(rows) // 2], rows[-1]]:
        assert r == clean(follow.one(r["seed"], full=True))
        result["followup_paths"] += 16
        for h in follow.HUNTERS:
            g = follow.play(r["seed"], h, "clear_last", True)
            key = h + ("-day2-stop" if r["first"]["hit"] else "-last-stop")
            assert all(g[k] == v for k, v in r["data"][key].items())
            result["followup_paths"] += 1
    assert clean(pilot.replay()) == json.loads(
        (pilot.ROOT / "summary.json").read_text()
    )
    paths = [Path(__file__), Path("scripts/analyze_coordination_v63.py")]
    for pattern in ("scripts/analyze_*_v65.py", "tests/test_*_v65.py"):
        paths += list(Path.cwd().glob(pattern))
    for folder in (root, ext, followup, pilot.ROOT):
        paths += [
            p
            for p in folder.iterdir()
            if p.name != "verification.json" and p.suffix in {".json", ".jsonl"}
        ]
    result["checksums"] = {
        str(p.resolve().relative_to(Path.cwd())): ref.digest(p) for p in paths
    }
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
