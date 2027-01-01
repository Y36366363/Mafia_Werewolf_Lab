"""Analytically marginalize both answer tokens on the offline control models."""

from statistics import mean
from itertools import product
from math import exp
import json, gzip
from scripts import local_bias_v70 as local
from scripts.analyze_replication_v70 import show, summarize

B = (0, 1)


def logits(name):
    with gzip.open(local.ROOT / (name + ".jsonl.gz")) as fp:
        data = {}
        for job, row in zip(local.design(), map(json.loads, fp), strict=True):
            assert list(job) == row[:5]
            data[job] = 1 / (1 + exp((row[5] - row[6]) / 0.3))
    return data


def summarize_one(data, models, i, fmt):
    c = data[i]
    labels = B if fmt == "letters" else [-1]
    jobs = list(product(range(16), B, labels))
    out = {}
    for name, probs in models.items():
        d = {}
        for mode in ("hidden", "visible", "credit", "guard"):
            v = show(c, mode)
            p = [probs[i, r, v, o, b] for r, o, b in jobs]
            d[mode + "_T"] = mean(p)
            d[mode + "_win"] = (1 - mean(p)) * c["paths"][0]["win"] + mean(p) * c[
                "paths"
            ][1]["win"]
            d[mode + "_repeat"] = mean(2 * x * (1 - x) for x in p)
            d[mode + "_second"] = mean(
                x if not o else 1 - x for x, (_, o, b) in zip(p, jobs)
            )
            if fmt == "letters":
                d[mode + "_B"] = mean(
                    x if not b else 1 - x for x, (_, o, b) in zip(p, jobs)
                )
        d["social_net"] = mean(
            (probs[i, r, 1, o, b] - probs[i, r, 0, o, b]) ** 2 for r, o, b in jobs
        )
        d["order_net"] = mean(
            (probs[i, r, v, 1, b] - probs[i, r, v, 0, b]) ** 2 for r, v, b in jobs
        )
        if fmt == "letters":
            d["label_net"] = mean(
                (probs[i, r, v, o, 1] - probs[i, r, v, o, 0]) ** 2 for r, v, o in jobs
            )
        out[name] = d
    agreement = {}
    a, b = models.values()
    for v in B:
        agreement[str(v)] = mean(
            a[i, r, v, o, k] * b[i, r, v, o, k]
            + (1 - a[i, r, v, o, k]) * (1 - b[i, r, v, o, k])
            for r, o, k in jobs
        )
    out["agreement"] = agreement
    return out


def analyze():
    f = local.live.load(local.ROOT / "freeze.json")
    for p, h in f["assets"].items():
        assert local.live.digest(local.Path(p)) == h
    for p, h in local.live.load(local.ROOT / "manifest.json").items():
        assert local.live.digest(local.ROOT / p) == h
    data = local.live.cases(16)
    models = {name: logits(name) for name in local.MODELS}
    out = {}
    for fmt in local.live.FORMATS:
        details = [summarize_one(data, models, i, fmt) for i in range(len(data))]
        out[fmt] = {k: summarize([x[k] for x in details]) for k in details[0]}
    return out


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2))
