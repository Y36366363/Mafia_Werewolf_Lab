"""Retrain in the difficult stratum, then test on an unseen batch."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import gzip, json, sys
from scripts import late_ally_v70 as late
from scripts import analyze_ally_v70 as stats

main = late.main
ROOT = Path("results/v70_readapt")
START = 342000000
N = 3072


def assets():
    a = late.assets()
    for p in (
        Path(__file__),
        late.ROOT / "stress.jsonl.gz",
        late.ROOT / "learned.json",
        Path("docs/readapt_protocol_v70.md"),
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = main.digest(p)
    return a


def seeds():
    with patch.object(main.lab.exp, "START", START), patch.object(main.lab.exp, "N", N):
        return [s for s, t in main.lab.exp.seeds() if t == "p"]


def fit():
    with late.context():
        return main.fit(main.run.read(late.ROOT, "stress"))


def execute():
    ROOT.mkdir(exist_ok=False)
    a = assets()
    main.run.sim.dump(ROOT / "freeze.json", dict(assets=a, start=START, n=N))
    model = ROOT / "learned.json"
    main.run.sim.dump(model, fit())
    idx = seeds()
    raw = ROOT / "holdout.jsonl.gz"
    with ProcessPoolExecutor(4) as pool, gzip.GzipFile(str(raw), "wb", mtime=0) as file:
        for j, batch in enumerate(
            pool.map(late.task, [idx[k : k + 8] for k in range(0, N, 8)])
        ):
            for r in batch:
                file.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if (j + 1) % 64 == 0:
                print((j + 1) * 8, flush=True)
    assert a == assets()
    main.run.sim.dump(
        ROOT / "manifest.json", {p.name: main.digest(p) for p in (raw, model)}
    )


def analyze():
    f = stats.load(ROOT / "freeze.json")
    assert f["n"] == N and f["start"] == START
    for k, h in f["assets"].items():
        assert main.digest(Path(k)) == h
    for p, h in stats.load(ROOT / "manifest.json").items():
        assert main.digest(ROOT / p) == h
    learned = stats.load(ROOT / "learned.json")
    assert fit() == learned
    rows = main.run.read(ROOT, "holdout")
    assert [r["seed"] for r in rows] == seeds()
    assert all(
        r["info"]["hit"] and r["info"]["roles"][r["info"]["victim"]] == "p"
        for r in rows
    )
    with late.context():
        matrix = main.matrix(rows)
        totals = stats.audit(rows)
    pairs = dict(
        natural=stats.load(late.ROOT / "learned.json")["final"],
        condition=learned["final"],
    )
    return dict(
        n=N,
        matrix=matrix,
        groups=totals,
        comparisons={
            a + "-" + b: main.rule.values(matrix, p, q)
            for a, (p, _) in pairs.items()
            for b, (_, q) in pairs.items()
        },
    )


if __name__ == "__main__":
    if "--run" in sys.argv:
        execute()
    else:
        print(json.dumps(analyze(), indent=2))
