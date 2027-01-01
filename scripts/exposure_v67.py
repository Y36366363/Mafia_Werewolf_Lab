"""Post-hoc Night 2 comparisons under the same fitted rule on both paths."""

from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import json

from mafia_lab.partial_v67 import leaf, predict
from scripts import run_partial_v67 as run


def exposure(job):
    r, trees = job
    scores = {}
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for v in run.VAR:
            info, day, path, _ = run.play(r["seed"], v, "trail", None)
            assert (
                info == r["info"] and day["exit"] == r["data"]["full"]["first"]["exit"]
            )
            scores[v] = day["features"][0]
            assert predict(trees[v], scores[v]) == run.get(r, v, "fit")["hunts"][0][2]
    result = {}
    for v in run.VAR[1:]:
        tree = trees[v]
        actual, base = scores[v], scores["full"]
        assert set(actual) == set(base)
        after, before = predict(tree, actual), predict(tree, base)
        select = {
            p
            for p, o, c, t, f, *_ in r["data"][v]["first"]["votes"]
            if o != c and not f and o == t
        }
        if select:
            key = select.intersection(actual)
            delta = [leaf(tree, actual[p]) - leaf(tree, base[p]) for p in key]
            result[v] = dict(
                deals=1,
                eligible=len(key),
                before=int(before in key),
                after=int(after in key),
                up=sum(z > 0 for z in delta),
                down=sum(z < 0 for z in delta),
                shift=sum(delta),
            )
    return result


def analyze(root):
    rows = [
        r for r in run.read(root, "test") if r["info"]["hit"] and not r["info"]["dead"]
    ]
    trees = json.loads((root / "trees.json").read_text())
    out = {v: Counter() for v in run.VAR[1:]}
    with ProcessPoolExecutor(5) as pool:
        for result in pool.map(exposure, [(r, trees) for r in rows], chunksize=8):
            for v, c in result.items():
                out[v].update(c)
    return out


if __name__ == "__main__":
    print(json.dumps(analyze(Path("results/v67")), indent=2))
