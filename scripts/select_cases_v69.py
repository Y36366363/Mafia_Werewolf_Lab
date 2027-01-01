"""Freeze matched civilian decisions without selecting on terminal winners."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import gzip, json
from scripts import diagnostic_v68 as diag

run = diag.run
digest = run.sim.ref.digest
START, N = 327000000, 1536
ROOT = Path("results/v69_cases")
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
        ("normal", True, 8),
        ("normal", False, 8),
        ("imitate", None, 16),
    ):
        group = []
        for x in rows:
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
    out = []
    for i in range(8):
        for g, j in [(0, i), (2, 2 * i), (1, i), (2, 2 * i + 1)]:
            out.append(
                dict(
                    groups[g][j],
                    alternative="AB"[j % 2],
                    visible_first=bool((j // 2) % 2),
                )
            )
    return out


def assets():
    a = diag.assets()
    for p in (Path(__file__), Path("docs/selective_protocol_v69.md")):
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
