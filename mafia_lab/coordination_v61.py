"""V61. Change mafia ballot correlation, leaving the one-kill rule intact."""
from dataclasses import replace
from random import Random

from . import policies
from .engine import Observation, Role, speech_order
from .simulation import decision_rng


def disclosed(obs: Observation):
    return {e.player: Role(e.outcome) for e in obs.public_events if e.kind == "role_reveal"}


def town_vote(obs, policy, rng, candidates=None):
    if obs.role == Role.CIVILIAN:
        roles = disclosed(obs)
        if roles:
            # This fixed police script only reports real hits. No new evidence
            # about the truth of a report is supplied by the referee.
            allowed = obs.alive if candidates is None else candidates
            for m in reversed(obs.messages):
                if (m.kind == "report" and m.verdict and roles.get(m.speaker) == Role.POLICE
                        and m.target != obs.player and m.target in allowed):
                    return m.target
            obs = replace(obs, messages=tuple(
                m for m in obs.messages
                if not (m.kind == "report" and roles.get(m.speaker) == Role.MAFIA)))
    return policies.vote(obs, policy, rng, candidates)


def mafia_options(obs: Observation, candidates=None, *, night=False):
    """Public claims first. Never consult live ballot prefixes in this pilot."""
    if obs.role != Role.MAFIA or obs.player not in obs.alive:
        raise ValueError("living mafia only")
    allies = policies.teammates(obs)
    pool = [s for s in speech_order(obs) if s not in allies
            and (candidates is None or s in candidates)]
    claims = policies.claimants(obs)
    pool = [s for s in pool if s in claims] or pool
    if night:
        # A predeclared, fallible threat cue for the mafia. Only resolved
        # first ballots on the most recent day count, never the PK ballot.
        roles = disclosed(obs)
        voters = {v for e in obs.public_events if e.kind == "vote" and e.day == obs.day
                  for v, t in e.ballots if roles.get(t) == Role.MAFIA}
        pool = [s for s in pool if s in voters] or pool
    return tuple(pool)


def ego_choice(obs, pool):
    return next(p for p in speech_order(obs, anchor=obs.player) if p in pool)


def night_probe(obs, seed):
    """Reconstruct teammate views only from information common to living mafia."""
    team = sorted(policies.teammates(obs))
    members = [p for p in team if p in obs.alive]
    independent, ego = [], []
    pool = mafia_options(obs, night=True)
    for p in members:
        local = replace(obs, player=p, teammates=tuple(t for t in team if t != p))
        if mafia_options(local, night=True) != pool:
            raise AssertionError("mafia views disagree on eligible choices")
        independent.append(decision_rng(seed, obs.day, "proposal", p).choice(pool))
        ego.append(ego_choice(local, pool))
    return dict(members=members, options=pool, independent=independent,
                ego=ego, anchor=[pool[0]] * len(members))


class Decisions:
    choose_inspection = staticmethod(policies.choose_inspection)
    message = staticmethod(policies.message)

    def __init__(self, mode: str, seed: int):
        if mode not in {"independent", "shared", "anchor", "ego"}:
            raise ValueError(mode)
        self.mode, self.seed = mode, seed
        self.first = {}
        self.probe = None
        self.day2_civilian = False

    def choose_kill(self, obs, policy, rng):
        if obs.day == 1:
            self.probe = night_probe(obs, self.seed)
        return rng.choice(mafia_options(obs, night=True))

    def vote(self, obs, policy, rng: Random, candidates=None):
        if obs.role != Role.MAFIA:
            if obs.day == 2 and obs.role == Role.CIVILIAN:
                self.day2_civilian = True
            return town_vote(obs, policy, rng, candidates)
        pool = mafia_options(obs, candidates)
        if not pool:
            return None
        if self.mode == "shared":
            # Extra private correlation device. Couple to the smallest
            # living mafia seat's ordinary independent draw for this round.
            leader = min(policies.teammates(obs).intersection(obs.alive))
            phase = "vote" if candidates is None else "pk_vote"
            rng = decision_rng(self.seed, obs.day, phase, leader)
        if self.mode == "anchor":
            target = pool[0]
        elif self.mode == "ego":
            target = ego_choice(obs, pool)
        else:
            target = rng.choice(pool)
        if obs.day == 1 and candidates is None:
            self.first[obs.player] = target
        return target
