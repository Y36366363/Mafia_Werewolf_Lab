"""Conservative Day 1 vote certificates and simultaneous population updates."""

from collections import Counter
from math import exp


def certificates(prefix, remaining, alive, team, actor, old, partner):
    assert actor in team and partner in team - {actor} and partner in alive
    assert old not in team and (old is None or old in alive)
    assert [p for p, t in prefix] + [actor] + list(remaining) == list(alive)
    tally = Counter(t for _, t in prefix if t is not None)
    rest = set(remaining)

    def bound(p, vote):
        return tally[p] + int(vote == p) + len(rest) - int(p in rest)

    others = set(alive) - team
    friends = set(alive) & team
    rival = max(tally[p] for p in alive if p != partner)
    lead = max(tally[p] for p in others)
    ceiling = bound(partner, partner)
    team_ceiling = max(bound(p, partner) for p in friends)
    locked = next(
        (
            p
            for p in sorted(others)
            if all(
                tally[p] + int(p == v) > max(bound(q, v) for q in alive if q != p)
                for v in (old, partner)
            )
        ),
        None,
    )
    return dict(
        ceiling=ceiling,
        rival=rival,
        team_ceiling=team_ceiling,
        lead=lead,
        target=ceiling < rival,
        team=team_ceiling < lead,
        lock=locked is not None,
        leader=locked,
    )


def mix(scores, epsilon):
    weights = [exp(x - max(scores)) for x in scores]
    return [(1 - epsilon) * w / sum(weights) + epsilon / len(weights) for w in weights]


def values(matrix, p, q):
    rows = [sum(x * y for x, y in zip(row, q, strict=True)) for row in matrix]
    cols = [
        sum(x * y for x, y in zip(col, p, strict=True))
        for col in zip(*matrix, strict=True)
    ]
    value = sum(x * y for x, y in zip(rows, p, strict=True))
    return dict(
        value=value,
        rows=rows,
        cols=cols,
        lower=min(cols),
        upper=max(rows),
        gap=max(rows) - min(cols),
    )


def train(batches, config):
    u = [0.0] * len(config["pool"])
    v = [0.0] * len(config["mafia"])
    history = []

    def current():
        return [mix(s, config["explore"]) for s in (u, v)]

    for matrix in batches:
        p, q = current()
        pay = values(matrix, p, q)
        history.append(dict(p=p, q=q, matrix=matrix, **pay))
        u = [a + config["eta"] * b for a, b in zip(u, pay["rows"], strict=True)]
        v = [a - config["eta"] * b for a, b in zip(v, pay["cols"], strict=True)]
    avg = [
        [sum(c) / len(history) for c in zip(*(s[key] for s in history), strict=True)]
        for key in ("p", "q")
    ]
    return dict(history=history, average=avg, final=current())
