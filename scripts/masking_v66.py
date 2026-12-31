"""Separate 10 percent noise sample for defending against the fitted hunter."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import gzip
import json
import sys
from scripts import run_adaptation_v66 as sim
from scripts.analyze_adaptation_v66 import paired
from scripts.fit_adaptation_v66 import routed, wins
from scipy.stats import binomtest

START, N, RATE = 304000000, 2048, 10
PLANS = ["first/last", "last/last", "day2/day2"]


class Disguise(sim.Trial):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.mask = "full"


def one(seed, full=False):
    # Run the same simulator, changing only the mask switch.
    out = {}
    for label, cls in [("plain", sim.Trial), ("disguised", Disguise)]:
        block = {}
        with patch.object(sim, "Trial", cls):
            for t in sim.T:
                if block and info["dead"] and not full:
                    continue
                paths = {}
                for h in sim.H:
                    if (
                        h in ("read", "joint")
                        and not full
                        and not paths["chase"]["flags"]
                    ):
                        continue
                    info, g, _ = sim.play(seed, t, RATE, h)
                    if not out:
                        out = dict(seed=seed, info=info)
                    assert info == out["info"]
                    paths[h] = g
                block[t] = paths
        out[label] = {str(RATE): block}
    return out


def task(start):
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        return [one(i) for i in range(start, start + 8)]


def assets():
    d = sim.frozen()
    for p in (
        Path(__file__),
        Path("docs/masking_protocol_v66.md"),
        Path("results/v66/selection.json"),
        Path("scripts/analyze_adaptation_v66.py"),
    ):
        d[str(p.resolve().relative_to(Path.cwd()))] = sim.ref.digest(p)
    return d


def run(root):
    root.mkdir(exist_ok=False, parents=True)
    hashes = assets()
    sim.dump(root / "freeze.json", dict(start=START, n=N, noise=RATE, assets=hashes))
    path = root / "mask.jsonl.gz"
    with (
        ProcessPoolExecutor(4) as pool,
        gzip.GzipFile(str(path), "wb", mtime=0, compresslevel=4) as f,
    ):
        for i, rows in enumerate(pool.map(task, range(START, START + N, 8))):
            for r in rows:
                f.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if (i + 1) % 16 == 0:
                print((i + 1) * 8, flush=True)
    assert assets() == hashes
    sim.dump(root / "manifest.json", {path.name: sim.ref.digest(path)})


def parts(rows, key):
    return [dict(seed=r["seed"], info=r["info"], data=r[key]) for r in rows]


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert (f["start"], f["n"], f["noise"]) == (START, N, RATE)
    for p, h in f["assets"].items():
        assert sim.ref.digest(Path(p)) == h, p
    path = root / "mask.jsonl.gz"
    assert (
        sim.ref.digest(path)
        == json.loads((root / "manifest.json").read_text())[path.name]
    )
    with gzip.open(path) as stream:
        rows = [json.loads(line) for line in stream]
    assert [r["seed"] for r in rows] == list(range(START, START + N))
    result = {}
    vec = {}
    for tag in ["plain", "disguised"]:
        sample = parts(rows, tag)
        result[tag] = dict(counts=wins(sample, RATE))
        for plan in PLANS:
            paths = [routed(r, RATE, plan, "joint") for r in sample]
            vec[tag, plan] = [g["win"] for g in paths]
            police = lambda r, p: p is not None and r["info"]["roles"][p] == "p"
            base = [routed(r, RATE, plan, "joint") for r in parts(rows, "plain")]
            result[tag][plan] = dict(
                wins=sum(vec[tag, plan]),
                changed_ballots=sum(g["d1"] != b["d1"] for g, b in zip(paths, base)),
                d1_mafia=sum(
                    g["exit"] is not None and r["info"]["roles"][g["exit"]] == "m"
                    for r, g in zip(sample, paths)
                ),
                d1_police=sum(police(r, g["exit"]) for r, g in zip(sample, paths)),
                n2=sum(police(r, g["hunts"][0][2]) for r, g in zip(sample, paths)),
                n3=sum(
                    len(g["hunts"]) >= 2 and police(r, g["hunts"][1][2])
                    for r, g in zip(sample, paths)
                ),
            )

    def compare(a, b):
        x = paired(vec[a], vec[b])
        n = x["gain"] + x["loss"]
        x["adjusted"] = min(1.0, 4 * binomtest(x["gain"], n).pvalue) if n else 1.0
        return x

    result["tests"] = {p: compare(("disguised", p), ("plain", p)) for p in PLANS}
    result["tests"]["split"] = compare(("disguised", PLANS[0]), ("disguised", PLANS[1]))
    return result


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "--run":
        run(root)
    print(json.dumps(analyze(root), indent=2))
