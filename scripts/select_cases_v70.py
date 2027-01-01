"""Freeze matched civilian decisions prioritizing high-impact cases."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import gzip, json
from scripts import diagnostic_v68 as diag

run = diag.run
digest = run.sim.ref.digest
START, N = 333000000, 1536
ROOT = Path("results/v70_cases")
load = lambda p: json.loads(p.read_text())


def seeds():
    result = []
    for n in range(START, START + 100000):
        if run.core.eligible(n):
            result.append(n)
            if len(result) == N:
                return result
    raise RuntimeError("not enough eligible cases")


def task(idx):
    model = load(diag.LEARNED)
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        return [
            r
            for s in idx
            for op in ("normal", "imitate")
            if (r := diag.probe(s, op, model))
        ]


def select(rows):
    used = set()
    groups = []
    for op, gate, n in (
        ("normal", True, 4),
        ("normal", False, 4),
        ("imitate", None, 8),
    ):
        group = []
        for x in sorted(rows, key=lambda r: (r["tier"], r["seed"])):
            if (
                x["seed"] in used
                or x["attack"] != op
                or (gate is not None and x["accepted"] != gate)
            ):
                continue
            if x["paths"][0]["exile"] == x["paths"][1]["exile"]:
                continue
            group.append(x)
            used.add(x["seed"])
            if len(group) == n:
                break
        assert len(group) == n
        groups.append(group)
    return [
        groups[g][j]
        for i in range(4)
        for g, j in [(0, i), (2, 2 * i), (1, i), (2, 2 * i + 1)]
    ]


def assets():
    a = diag.assets()
    for p in (Path(__file__), Path("docs/replication_protocol_v70.md")):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def execute():
    ROOT.mkdir(exist_ok=False)
    a = assets()
    run.sim.dump(ROOT / "freeze.json", dict(assets=a, start=START, n=N))
    idx = seeds()
    rows = []
    file = ROOT / "cases.jsonl.gz"
    with ProcessPoolExecutor(5) as pool, gzip.GzipFile(str(file), "wb", mtime=0) as fp:
        for batch in pool.map(task, [idx[i : i + 8] for i in range(0, N, 8)]):
            for x in batch:
                fp.write((json.dumps(x, separators=(",", ":")) + "\n").encode())
                rows.append(x)
    assert assets() == a
    sel = ROOT / "selected.json"
    run.sim.dump(sel, select(rows))
    run.sim.dump(ROOT / "manifest.json", {p.name: digest(p) for p in (sel, file)})
    print(len(rows), len(load(sel)))


if __name__ == "__main__":
    execute()
