"""Verify v67 from disk, without contacting a model service."""

from pathlib import Path
from unittest.mock import patch
import json
from collections import Counter

from scripts import run_partial_v67 as run, analyze_partial_v67 as report
from scripts import (
    coalition_v67 as coalition,
    second_vote_v67 as second,
    peers_v67 as peer,
)


def clean(x):
    return json.loads(json.dumps(x))


def verify():
    main = Path("results/v67")
    folders = [
        main,
        Path("results/v67_coalition"),
        Path("results/v67_second"),
        peer.ROOT,
    ]
    for folder, analyze in zip(
        folders, [report.analyze, coalition.analyze, second.analyze, peer.replay]
    ):
        assert clean(analyze(folder)) == json.loads(
            (folder / "summary.json").read_text()
        )
    trees = json.loads((main / "trees.json").read_text())
    expanded = 0
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for section in ("train", "validation", "test"):
            rows = run.read(main, section)
            for r in (rows[0], rows[len(rows) // 2], rows[-1]):
                ref = clean(
                    run.one(r["seed"], None if section == "train" else trees, full=True)
                )
                assert r["info"] == ref["info"]
                for v in run.VAR:
                    assert r["data"][v]["first"] == ref["data"][v]["first"]
                    for h in ref["data"][v]["paths"]:
                        assert run.get(r, v, h) == run.get(ref, v, h)
                        expanded += 1
    logs = list(map(json.loads, (peer.ROOT / "calls.jsonl").read_text().splitlines()))
    assert len(logs) == 48
    status = Counter()
    for r in logs:
        d = json.loads(r["prompt"].split("\n")[-1])
        final = "initial_in_mafia_order" in d
        assert set(d) == {"mafia", "you", "alive", "speech", "votes", "options"} | (
            {"initial_in_mafia_order"} if final else set()
        )
        assert all(
            set(m)
            == {"kind", "day", "speaker", "context", "target", "verdict", "targets"}
            for m in d["speech"]
        )
        assert set(d["options"].values()) <= set(d["alive"]) - set(d["mafia"])
        key = r["provider"] + "-" + ("revision" if final else "initial") + "-"
        status[
            key
            + (
                "valid"
                if peer.parse(r.get("raw"), 1 if final else 4)
                else r.get("error", "invalid")
            )
        ] += 1
    from scripts import exposure_v67

    assert clean(exposure_v67.analyze(main)) == json.loads(
        (main / "exposure.json").read_text()
    )
    source = [
        Path(exposure_v67.__file__),
        Path(__file__),
        Path(report.__file__),
        Path("tests/test_partial_v67.py"),
    ]
    for folder in folders:
        source.extend(
            p
            for p in folder.glob("*.json*")
            if p.name != "verification.json" and not p.name.endswith(".gz")
        )
    return dict(
        main_paths=expanded,
        coalition_paths=32,
        second_paths=28,
        live_requests=0,
        recorded=status,
        checksums={
            str(p.resolve().relative_to(Path.cwd())): run.sim.ref.digest(p)
            for p in sorted(source)
        },
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
