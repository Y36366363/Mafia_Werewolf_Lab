"""Fit on the training block only. Rows are (hit timing, clear timing)."""

import gzip
import json
from itertools import product
import numpy as np
from scipy.optimize import linprog
from scripts.run_adaptation_v66 import CFG, T, H, get

PLANS = [a + "/" + b for a, b in product(T, T)]


def read(root, section):
    start, n = CFG[section]
    with gzip.open(root / (section + ".jsonl.gz")) as f:
        rows = [json.loads(line) for line in f]
    assert [r["seed"] for r in rows] == list(range(start, start + n))
    return rows


def routed(row, rate, plan, h):
    return get(row, rate, plan.split("/")[0 if row["info"]["hit"] else 1], h)


def wins(rows, rate):
    return [[sum(routed(r, rate, p, h)["win"] for r in rows) for h in H] for p in PLANS]


def select(counts, n):
    matrix = np.array(counts) / n
    # Maximize v subject to every column payoff >= v.
    lp = linprog(
        [0] * len(PLANS) + [-1],
        A_ub=np.column_stack((-matrix.T, np.ones(len(H)))),
        b_ub=np.zeros(len(H)),
        A_eq=[[1] * len(PLANS) + [0]],
        b_eq=[1],
        method="highs",
    )
    assert lp.success
    w = np.maximum(lp.x[:-1], 0)
    w = w / w.sum()
    assert abs(min(w @ matrix) + lp.fun) < 1e-8
    pure = PLANS[int(matrix.min(axis=1).argmax())]
    return dict(
        wins=counts,
        replies={p: H[int(v.argmin())] for p, v in zip(PLANS, matrix)},
        pure=pure,
        mix=dict(zip(PLANS, w.tolist())),
        mix_reply=H[int(np.round(w @ matrix, 12).argmin())],
    )


def fit(root):
    rows = read(root, "fit")
    return {
        str(rate): select(wins(rows, rate), len(rows)) for rate in CFG["noise_percent"]
    }
