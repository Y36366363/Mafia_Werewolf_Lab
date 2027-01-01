"""Public Day 1 source checks and a history-only continuation selector."""

from collections import Counter
from .policies import teammates


def evidence(obs):
    reports = {
        m.speaker: m.target
        for m in obs.messages
        if m.day == 1 and m.context == "day" and m.kind == "report" and m.verdict
    }
    nominations = {
        (m.speaker, m.target)
        for m in obs.messages
        if m.day == 1 and m.context == "day" and m.kind == "nominate"
    }
    return reports, nominations


def source(p, target, reports, nominations):
    if p in reports and reports[p] != target:
        return 0
    return 2 if (p, target) in nominations else 1


def assess(prefix, sole, ev, style):
    """Return accepted target, pair and its observable risk markers."""
    if sole is None or style == "base":
        return None
    reports, nominations = ev
    for j, (q, t) in enumerate(prefix):
        if t is None or t == sole:
            continue
        for i, (p, a) in enumerate(prefix[:j]):
            if a != t or p == q:
                continue
            x, y = [source(k, t, reports, nominations) for k in (p, q)]
            flags = [min(x, y) == 0, x == y == 2, j == i + 1 and max(x, y) <= 1]
            if style != "crowd" and (min(x, y) == 0 or x + y < 2):
                continue
            if style not in ("crowd", "credit") and any(flags):
                continue
            return [t, p, q, x, y, flags]
    return None


def leaders(tally):
    high = max(tally.values(), default=0)
    return sorted(p for p, n in tally.items() if n == high)


def forecast(prefix, actor, old, checked, remaining, sole, ev):
    def branch(t):
        new = prefix + [(actor, t)]
        accepted = assess(new, sole, ev, "guard")
        call = accepted[0] if accepted else sole
        count = Counter(x for p, x in new if x is not None)
        possible = count[checked] + len(remaining) >= max(count.values(), default=0)
        count[call] += sum(p != call for p in remaining)
        return leaders(count), call, possible

    a, _, _ = branch(old)
    b, call, possible = branch(checked)
    return call == checked and possible and checked in b and a != b, [a, b]


def context(obs):
    team = teammates(obs)
    first = next(
        e.ballots for e in obs.public_events if e.kind == "vote" and e.day == 1
    )
    reports, _ = evidence(obs)
    k = sum(t in team for p, t in first)
    counts = Counter(t for p, t in first if t is not None and t not in reports.values())
    return f"{int(max(counts.values(),default=0)>=2)}-{min(2,k)}"


def minority(obs, fallback):
    votes = next(
        e.ballots for e in obs.public_events if e.kind == "vote" and e.day == 1
    )
    counts = Counter(t for p, t in votes)
    team = teammates(obs)
    pool = [
        (counts[t], (p - obs.deaths[0].player) % obs.rules.n_players, p)
        for p, t in votes
        if p in obs.alive and p not in team and t in team
    ]
    return min(pool)[2] if pool else fallback


def policy(log, cfg):
    """The only training input is (context, executed arm, mafia win)."""
    arms = cfg["arms"]
    all_n = Counter()
    total = Counter()
    n = Counter()
    won = Counter()
    for key, h, w in log:
        assert h in arms and w in (0, 1)
        all_n[h] += 1
        total[h] += w
        n[key, h] += 1
        won[key, h] += w
    result = {}
    for k in (f"{p}-{m}" for p in range(2) for m in range(3)):
        values = {}
        for h in arms:
            prior = total[h] / all_n[h] if all_n[h] else 0.5
            values[h] = (won[k, h] + cfg["prior"] * prior) / (n[k, h] + cfg["prior"])
        result[k] = dict(
            action=max(arms, key=values.get),
            scores=values,
            counts={h: [won[k, h], n[k, h]] for h in arms},
        )
    return result
