"""Additional local screening for a single correct proposer on disjoint new deals."""

from pathlib import Path
from unittest.mock import patch
from random import Random
import json, gzip
from scripts import local_anonymous_v72 as local

old, live = local.old, local.live
cases = live.cases
ROOT = Path("results/v72_minority")
START = 356000000


def generate():
    rows = []
    with patch.object(cases.sim.strategies_v16, "seat_scores", cases.sim.seat_scores):
        for s in range(START, START + 12000):
            c = cases.prev.cases.probe(s)
            if c:
                rows.append(c)
                if len(cases.prev.cases.select(rows)) == 64:
                    return json.loads(json.dumps(rows))
    raise RuntimeError("cases")


def design():
    rng = Random(7264)
    rows = []
    for _ in range(4):
        rot = list(range(16))
        order = list(range(8)) * 2
        rng.shuffle(rot)
        rng.shuffle(order)
        rows.extend(zip(rot, order))
    return rows


def experiment(data, score):
    result = []
    for i, c in enumerate(data):
        v = cases.view(c, i)
        ps = v["voters"]
        logits = score(
            [local.prompt(v, p, "propose", b, {}, []) for p in ps for b in (0, 1)]
        )
        packet = [
            int(logits[2 * j + b][1] > logits[2 * j + b][0])
            for j, b in enumerate(v["order"])
        ]
        unique = sum(c["paths"][k]["win"] for k in packet) == 1
        record = dict(propose=logits, unique=unique)
        if unique:
            first = True

            def cached(batch):
                nonlocal first
                if first:
                    first = False
                    return logits
                return score(batch)

            with patch.object(cases, "design", lambda: [design()[i]]):
                record["full"] = local.experiment([c], cached)[0]
        result.append(record)
    return result


def assets():
    a = local.assets()
    for f in (Path(__file__), Path("docs/minority_protocol_v72.md")):
        a[str(f.resolve().relative_to(Path.cwd()))] = live.digest(f)
    return a


def execute():
    with patch.object(cases, "design", design):
        rows = generate()
        data = cases.prev.cases.select(rows)
        with (
            patch.object(old, "ROOT", ROOT),
            patch.object(old, "experiment", experiment),
            patch.object(old.live, "data", lambda n: data),
            patch.object(old.live, "assets", assets),
        ):
            old.execute()
        live.dump(ROOT / "pairs.json", rows)
        manifest = live.load(ROOT / "manifest.json")
        manifest["pairs.json"] = live.digest(ROOT / "pairs.json")
        live.dump(ROOT / "manifest.json", manifest)


def summary():
    rows = live.load(ROOT / "pairs.json")
    assert generate() == rows
    data = cases.prev.cases.select(rows)
    out = {}
    with patch.object(cases, "design", design):
        for m in old.MODELS:
            with gzip.open(ROOT / (m + ".json.gz")) as fp:
                raw = json.load(fp)
            assert (
                raw["commit"]
                == live.load(Path("results/v70_local") / (m + ".json"))["commit"]
            )
            it = iter(
                v
                for row in raw["rows"]
                for v in [
                    row["propose"],
                    *list(row.get("full", {}).get("raw", {}).values())[1:],
                ]
            )
            z = experiment(data, lambda batch: next(it))
            assert json.loads(json.dumps(z)) == raw["rows"] and next(it, None) is None
            scored = [
                local.stats.score(i, c, r["full"]["record"])
                for i, (c, r) in enumerate(zip(data, z))
                if r["unique"]
            ]
            assert all(d["correct"] == 1 for d in scored)
            out[m] = dict(
                screened=len(data), primary=local.stats.summarize(scored), rows=scored
            )
    return out


if __name__ == "__main__":
    execute()
    live.dump(ROOT / "summary.json", summary())
