"""Independent historical comparisons and replay of selected v63 holdout rows."""

import importlib
import json
from pathlib import Path
import sys
from scripts.analyze_coordination_v63 import analyze, read, get
from scripts.run_coordination_v63 import CFG, digest, one, run_game

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    old = importlib.import_module("run_selective_v60")
finally:
    sys.path.pop(0)


def validate_old():
    spec, q = old.prior.setup(old.load(old.CONFIG))
    count = 0
    for seed in (256000006, 256000446, 254000000, 254000119):
        for night in CFG["night"]:
            for op in CFG["opponents"]:
                original = old.play_selective(spec, q, seed, night, op)
                out, _, _ = run_game("448", seed, night, op, legacy=True, trace=True)
                assert (
                    out.transcript == original["events"]
                    and out.good_win == original["win"]
                )
                count += 1
    return count


def verify(root):
    summary = analyze(root)
    assert summary == json.loads((root / "summary.json").read_text())
    result = dict(v60_matched=validate_old(), full_openings={}, replayed_arms=0)
    for board in CFG["boards"]:
        rows = read(root, board)
        indices = [0, len(rows) // 2, len(rows) - 1]
        result["full_openings"][board] = [rows[i]["seed"] for i in indices]
        for index in indices:
            row = rows[index]
            full = json.loads(json.dumps(one(board, row["seed"], full=True)))
            assert row["roles"] == full["roles"] and row["basic"] == full["basic"]
            for key, actual in full["data"].items():
                assert get(row, key) == actual, (board, row["seed"], key)
            result["replayed_arms"] += len(full["data"]) + len(full["basic"])
    files = [
        Path("scripts/verify_coordination_v63.py"),
        Path("scripts/analyze_coordination_v63.py"),
        Path("tests/test_coordination_v63.py"),
        root / "summary.json",
        root / "manifest.json",
    ]
    result["checksums"] = {str(p): digest(p) for p in files}
    return result


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
