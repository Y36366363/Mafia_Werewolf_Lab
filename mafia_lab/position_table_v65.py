"""Exact vectorized v16 equal-model posterior for 4k games (2 <= k <= 6).

Rotate the first victim to zero. Integer weights share a denominator, including
the v15 decoy's exposure comparison. Only convert to Fraction after summing.
"""

from functools import lru_cache
from fractions import Fraction
from itertools import combinations
from math import lcm, comb
import numpy as np


@lru_cache(maxsize=1)
def weights(k):
    assert 2 <= k <= 6
    n = 4 * k
    seats = np.array(list(combinations(range(1, n), k)), dtype=np.int32)
    m = len(seats)
    belongs = np.zeros((m, n), dtype=np.int8)
    belongs[np.arange(m)[:, None], seats] = 1
    denominator = lcm(*range(1, 3 * k + 1))
    assert m * denominator * 400 < 2**63

    def at(i):
        return np.roll(belongs, -i, axis=1)

    def group(start, end):
        return sum(at(i) for i in range(start, end))

    safe = 1 - at(1)
    middle = group(4, 9) if n > 8 else group(4, 8)
    front, front6 = group(2, 5), group(2, 7)
    late, last = group(-4, 0), at(-1)

    def weight(*features):
        score = safe.astype(np.int32)
        for feature in features:
            score = score * 10 + feature
        score[belongs == 1] = -1
        tied = score == score.max(axis=1, keepdims=True)
        return tied[:, 0] * (denominator // tied.sum(axis=1))

    mid = weight(middle, front6, late, front)
    back = weight(late, last, middle, front)
    uniform = denominator // (n - k)
    # v15 public prior is the mean of random, middle, late and a five-way mix.
    prior = 5 * uniform + 6 * (mid + back) + weight(front, front6, late, last)
    prior += weight(at(2) + last, front + late, middle, front6)
    prior += weight(np.minimum(front, late), front + late, middle, last)
    exposure = prior @ belongs
    cost = sum(exposure[(seats[:, j, None] - np.arange(n)) % n] for j in range(k))
    legal = belongs == 0
    allowed = legal & (safe == np.max(safe * legal, axis=1, keepdims=True))
    cost[~allowed] = np.iinfo(np.int64).max
    best = allowed & (cost == cost.min(axis=1, keepdims=True))
    tied = best & (late == (late * best).max(axis=1, keepdims=True))
    decoy = tied[:, 0] * (denominator // tied.sum(axis=1))
    # v16: 49/50 times (3 middle + 3 late + 2 decoy)/8 plus uniform/50.
    w = 49 * (3 * mid + 3 * back + 2 * decoy) + 8 * uniform
    assert len(w) == comb(n - 1, k)
    assert int(w.sum()) * n == comb(n, k) * 400 * denominator
    return belongs, w


@lru_cache(maxsize=10000)
def row(k, excluded):
    bits, w = weights(k)
    ok = ~bits[:, excluded].any(axis=1)
    v = w[ok]
    total = int(v.sum())
    return tuple(Fraction(int(x), total) for x in v @ bits[ok])


def seat_scores(obs, known_good, prior_model):
    k = obs.rules.mafia
    n = obs.rules.n_players
    assert obs.rules.direction == 1 and n == 4 * k and prior_model == "equal"
    base = obs.deaths[0].player
    r = row(k, tuple(sorted((p - base) % n for p in known_good)))
    return {p: r[(p - base) % n] for p in range(n)}
