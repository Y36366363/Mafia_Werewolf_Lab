"""Public civilian replay at a prospective second vote, before future ballots."""

from collections import Counter
from dataclasses import replace
from .disclosure_v65 import as_civilian, civil_actions, explain
from .policies import teammates


def replay(obs, policy, player, target):
    view = replace(as_civilian(obs, player), public_events=(), pending_pk=())
    assert not view.investigations and not view.teammates and view.day == 1
    messages = view.messages
    i = next(
        i for i, m in enumerate(messages) if m.speaker == player and m.context == "day"
    )
    if messages[i].kind in ("report", "police"):
        return [None, False, False]
    expected = civil_actions(replace(view, messages=messages[: i + 1]), policy)
    actual = [
        (m.kind, m.target)
        for m in messages
        if m.speaker == player and m.kind in {"nominate", "accuse", "shortlist"}
    ]
    vote = explain(view, policy, retain=True)["target"]
    return [vote, expected != actual, vote != target]


def screen(obs, policy, target):
    (first,) = [
        p
        for e in obs.public_events
        if e.kind == "live_vote"
        for p, t in e.ballots
        if t == target
    ]
    a = replay(obs, policy, first, target)
    b = replay(obs, policy, obs.player, target)
    return dict(
        first=first,
        actor=obs.player,
        target=target,
        prior=a,
        own=b,
        strict=not any(b[1:]),
        relative=sum(b[1:]) <= sum(a[1:]),
    )


def latest(obs, base, flags, joint):
    assert joint and not obs.investigations
    allies = teammates(obs)
    pool = set(obs.alive) - allies
    counts = Counter(
        p
        for e in obs.public_events
        if e.kind == "vote"
        for p, t in e.ballots
        if p in pool and t in allies
    )
    for p, bits in flags.items():
        if p in pool:
            counts[p] += sum(bits)
    if max(counts.values(), default=0) == 0:
        return base
    return max(
        pool,
        key=lambda p: (counts[p], (p - obs.deaths[0].player) % obs.rules.n_players),
    )
