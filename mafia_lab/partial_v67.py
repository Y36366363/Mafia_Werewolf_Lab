"""Local Day 1 vote gates and candidate ranking without access to hidden labels."""

from collections import Counter
from .engine import Role
from .policies import teammates
from .simulation import decision_rng


def retain(mode, keep, seed, seat, original, positive, prefix, left):
    if mode in keep:
        return decision_rng(seed, 1, "v67_keep", seat).random() < keep[mode]
    if mode not in ("support", "reach", "hit"):
        raise ValueError(mode)
    if positive is None or original != positive:
        return False
    votes = Counter(t for t in prefix if t is not None)
    if mode == "support":
        return votes[positive] > 0
    if mode == "reach":
        return votes[positive] + left >= max(votes.values(), default=0)
    return True


def officer_vote(obs, original, cover, mode, keep, seed):
    if obs.role != Role.POLICE or obs.day != 1 or obs.pending_pk:
        raise ValueError("regular first officer ballot required")
    team = teammates(obs)
    prefix = dict(
        pair
        for e in obs.public_events
        if e.kind == "live_vote" and e.day == 1
        for pair in e.ballots
    )
    left = len(team.intersection(obs.alive) - set(prefix))
    positive = next(
        (c.target for c in obs.investigations if c.is_mafia and c.target in obs.alive),
        None,
    )
    use = cover in team or retain(
        mode, keep, seed, obs.player, original, positive, prefix.values(), left
    )
    actual = original if use else cover
    assert actual not in team
    return actual, [
        obs.player,
        original,
        cover,
        actual,
        cover in team,
        positive,
        left,
        list(prefix.values()),
    ]


FEATURES = (
    "day",
    "first_order",
    "anti_first",
    "anti_last",
    "anti_total",
    "vote_deviation",
    "speech_deviation",
    "first_bloc",
    "last_bloc",
    "received_first",
    "received_last",
    "first_against_claim",
    "first_against_claim_target",
    "first_nomination",
    "first_abstain",
    "first_pk_anti",
    "first_report_count",
    "first_dead_report",
    "living_allies",
    "alive",
)


def candidates(obs, flags):
    if obs.role != Role.MAFIA or obs.investigations or obs.day < 1:
        raise ValueError("mafia view required")
    team = teammates(obs)
    pool = sorted(
        set(obs.alive) - team,
        key=lambda p: (p - obs.deaths[0].player) % obs.rules.n_players,
    )
    votes = [dict(e.ballots) for e in obs.public_events if e.kind == "vote"]
    pk = next(
        (
            dict(e.ballots)
            for e in obs.public_events
            if e.kind == "pk_vote" and e.day == 1
        ),
        {},
    )
    claims = [m for m in obs.messages if m.day == 1 and m.kind in ("police", "report")]
    sources = {m.speaker for m in claims}
    accused = {m.target for m in claims if m.verdict}
    nom = {m.speaker for m in obs.messages if m.day == 1 and m.kind == "nominate"}
    first, last = votes[0], votes[-1]
    a, b = Counter(first.values()), Counter(last.values())
    out = {}
    for p in pool:
        s, v = flags.get(p, (False, False))
        x, y = first[p], last[p]
        out[p] = list(
            map(
                int,
                (
                    obs.day,
                    (p - obs.deaths[0].player) % obs.rules.n_players,
                    x in team,
                    y in team,
                    sum(row[p] in team for row in votes),
                    v,
                    s,
                    a[x],
                    b[y],
                    a[p],
                    b[p],
                    x in sources,
                    x in accused,
                    p in nom,
                    x is None,
                    pk.get(p) in team,
                    len(claims),
                    obs.deaths[0].player in sources,
                    len(team.intersection(obs.alive)),
                    len(obs.alive),
                ),
            )
        )
    return out


def leaf(tree, row):
    i = 0
    while tree[i][0] >= 0:
        col, cut, left, right, _, _ = tree[i]
        i = left if row[col] <= cut else right
    return tree[i][4]


def predict(tree, features):
    return max(features, key=lambda p: leaf(tree, features[p]))
