"""Independent validation of a timing switch after the full-disguise experiment."""

import gzip
import json
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
from scipy.stats import binomtest
from scripts import masking_v66 as mask
from scripts.fit_adaptation_v66 import select, routed, wins
from scripts.analyze_adaptation_v66 import paired

sim = mask.sim
START, N = 305000000, 2048
PLAN = "day2/last"
TRAIN = Path("results/v66_mask/summary.json")


def selection():
    x = select(json.loads(TRAIN.read_text())["disguised"]["counts"], mask.N)
    assert x["pure"] == PLAN
    return x


def one(seed):
    data = {}
    with patch.object(sim, "Trial", mask.Disguise):
        for t in sim.T:
            data[t] = {}
            for h in sim.H:
                x, g, _ = sim.play(seed, t, mask.RATE, h)
                if not data[t] and t == sim.T[0]:
                    info = x
                assert x == info
                data[t][h] = g
    return dict(seed=seed, info=info, data={str(mask.RATE): data})


def task(start):
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        return [one(i) for i in range(start, start + 8)]


def assets():
    d = mask.assets()
    for p in (Path(__file__), Path("docs/confirmation_protocol_v66.md"), TRAIN):
        d[str(p.resolve().relative_to(Path.cwd()))] = sim.ref.digest(p)
    return d


def run(root):
    root.mkdir(exist_ok=False, parents=True)
    hashes = assets()
    sim.dump(
        root / "freeze.json",
        dict(start=START, n=N, rate=mask.RATE, selection=selection(), assets=hashes),
    )
    path = root / "confirm.jsonl.gz"
    with (
        ProcessPoolExecutor(6) as pool,
        gzip.GzipFile(str(path), "wb", mtime=0, compresslevel=4) as f,
    ):
        for i, rows in enumerate(pool.map(task, range(START, START + N, 8))):
            for r in rows:
                f.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if (i + 1) % 32 == 0:
                print((i + 1) * 8, flush=True)
    assert assets() == hashes
    sim.dump(root / "manifest.json", {path.name: sim.ref.digest(path)})


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert (f["start"], f["n"], f["rate"]) == (START, N, mask.RATE)
    for p, h in f["assets"].items():
        assert sim.ref.digest(Path(p)) == h, p
    path = root / "confirm.jsonl.gz"
    assert (
        sim.ref.digest(path)
        == json.loads((root / "manifest.json").read_text())[path.name]
    )
    with gzip.open(path) as stream:
        rows = [json.loads(line) for line in stream]
    assert [r["seed"] for r in rows] == list(range(START, START + N))
    for r in rows:
        for h in sim.H:
            arms = [sim.get(r, mask.RATE, t, h) for t in sim.T]
            if r["info"]["dead"]:
                assert arms[0] == arms[1] == arms[2]
            for g in arms:
                assert all(p in pub or not pub for _, _, p, pub in g["hunts"])
                assert all(not speech for speech, vote in g["flags"].values())
    for r in [rows[0], rows[N // 2], rows[-1]]:
        assert r == json.loads(json.dumps(one(r["seed"])))
    assert f["selection"] == selection()
    reply = f["selection"]["replies"]

    def compare(a, b):
        x = paired(a, b)
        n = x["gain"] + x["loss"]
        x["adjusted"] = min(1.0, 7 * binomtest(x["gain"], n).pvalue) if n else 1.0
        return x

    def adapt(p):
        return [routed(r, mask.RATE, p, reply[p])["win"] for r in rows]

    tests = {p: compare(adapt(PLAN), adapt(p)) for p in mask.PLANS}
    groups = {}
    for key in ("hit", "clear", "dead"):
        g = [
            r
            for r in rows
            if ("dead" if r["info"]["dead"] else "hit" if r["info"]["hit"] else "clear")
            == key
        ]
        vals = {
            t: [sim.get(r, mask.RATE, t, reply[PLAN])["win"] for r in g] for t in sim.T
        }
        groups[key] = dict(n=len(g), wins={t: sum(v) for t, v in vals.items()})
        if key != "dead":
            action = "day2" if key == "hit" else "last"
            for t in sim.T:
                if action != t:
                    tests[key + "-" + t] = compare(vals[action], vals[t])
    assert len(tests) == 7
    return dict(
        matrix=wins(rows, mask.RATE), fixed=reply[PLAN], groups=groups, tests=tests
    )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "--run":
        run(root)
    else:
        print(json.dumps(analyze(root), indent=2))
