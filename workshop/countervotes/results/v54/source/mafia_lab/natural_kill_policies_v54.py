"""Night 2 kill policies using only mafia observations and public Day 1 play."""
from collections import Counter
from random import Random

from .engine import Observation
from .paired_source_routing_v40 import current_calls
from .policies import teammates
from .strategies_v13 import _order_after
from .strategies_v14 import _best, _geometry_score
from .strategies_v16 import _best_victim


def choose_natural_target(obs: Observation, original: int, mode: str, rng: Random) -> int:
    if mode == "default":
        return original
    if mode == "position":
        return _best_victim(obs, "safe_late", rng)
    if mode != "influence":
        raise ValueError(f"unknown natural kill policy: {mode}")

    allies = teammates(obs).intersection(obs.alive)
    candidates = set(obs.alive) - allies
    calls = current_calls(obs)
    first_ballots = next(
        (dict(event.ballots) for event in obs.public_events
         if event.day == obs.day and event.kind == "vote"),
        {},
    )
    support = Counter(
        target for voter, target in first_ballots.items()
        if voter in candidates and target is not None
    )

    scores = {}
    for seat in candidates:
        target = calls.get(seat)
        # A player's own ballot does not show coordination with anyone else.
        agreement = support[target] - int(target is not None and first_ballots.get(seat) == target)
        scores[seat] = agreement, _geometry_score("safe_late", _order_after(obs, seat), allies)
    return _best(scores, rng)
