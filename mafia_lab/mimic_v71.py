"""Conditional ballot distributions and own-reward-only learning."""

from collections import Counter
from random import Random
from .ally_v70 import mix


def civilian(alive, actor, center, error):
    others = sorted(set(alive) - {actor, center})
    assert actor != center and (center is None or center in alive) and 0 < error < 1
    return {center: 1 - error, **dict.fromkeys(others, error / len(others))}


def distance(a, b):
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys()) / 2


def draw(law, u):
    for k, x in law.items():
        u -= x
        if u < 0:
            return k
    assert u < 1e-10
    return k


def options(prefix, order, team, old, law, u, retain):
    base = draw(law, u)
    if retain:
        return dict.fromkeys(
            ("protect", "safe", "lock", "conditional", "copy"), old
        ), dict.fromkeys(
            ("protect", "safe", "lock", "conditional", "copy"), distance({old: 1}, law)
        )
    assert old not in team
    rest = set(order[len(prefix) + 1 :])
    tally = Counter(t for _, t in prefix if t is not None)
    others = set(order) - team
    lead = max(tally[t] for t in others)

    def ceiling(t, v):
        return tally[t] + int(t == v) + len(rest) - int(t in rest)

    allowed = {
        v
        for v in law
        if v not in team or max(ceiling(t, v) for t in set(order) & team) < lead
    }

    def winner(v):
        return next(
            (
                t
                for t in others
                if tally[t] + int(t == v) > max(ceiling(q, v) for q in order if q != t)
            ),
            None,
        )

    fixed = winner(old)
    locked = {v for v in law if fixed is not None and winner(v) == fixed}

    def redirect(pool):
        a = Counter()
        for t, x in law.items():
            a[t if t in pool else old] += x
        return a

    mass = sum(law[t] for t in law if t in allowed)
    restricted = {t: x / mass for t, x in law.items() if t in allowed}
    actions = dict(
        protect=old,
        safe=base if base in allowed else old,
        lock=base if base in locked else old,
        conditional=draw(restricted, u),
        copy=base,
    )
    laws = dict(
        protect={old: 1},
        safe=redirect(allowed),
        lock=redirect(locked),
        conditional=restricted,
        copy=law,
    )
    return actions, {k: distance(law, v) for k, v in laws.items()}


class Learner:
    def __init__(self, n, seed, eta, explore):
        self.score = [0.0] * n
        self.eta, self.explore = eta, explore
        self.rng = Random(seed)
        self.pending = None

    def probabilities(self):
        return mix(self.score, self.explore)

    def choose(self):
        assert self.pending is None
        p = self.probabilities()
        i = self.rng.choices(range(len(p)), p)[0]
        self.pending = (i, p[i])
        return i

    def update(self, i, reward):
        assert reward in (0, 1) and self.pending and i == self.pending[0]
        self.score[i] += self.eta * (reward - 0.5) / self.pending[1]
        self.pending = None
