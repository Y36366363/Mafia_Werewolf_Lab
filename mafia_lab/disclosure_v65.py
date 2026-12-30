"""Observation-only release timing and public inference on Day 1."""

from dataclasses import replace
from random import Random
from .coordination_v63 import Study, cover
from .engine import Message, Role, speech_order
from .hit_candidates_v37 import explain
from .policies import teammates
from .returning_sources_v47 import ReportTimingAPI
from .simulation import decision_rng
from .strategies_v12 import _latest_investigation
from .strategies_v31 import after_speech, GoodPolicyV31


def as_civilian(obs, p):
    return replace(obs, player=p, teammates=(), role=Role.CIVILIAN, investigations=())


def civil_actions(obs, policy):
    result = after_speech(obs, policy, Random(0))
    return [
        (m.kind, m.target)
        for m in (result if isinstance(result, tuple) else (result,))
        if m and m.kind in {"nominate", "accuse", "shortlist"}
    ]


def signals(obs, policy):
    """Reconstruct the ordinary public prefixes from the living mafia view at N2."""
    assert obs.role == Role.MAFIA and obs.day == 1 and not obs.investigations
    dead = obs.deaths[0]
    messages = tuple(
        m
        for m in obs.messages
        if m.context != "pk" and (m.context == "day" or m.speaker == dead.player)
    )
    base = replace(
        obs,
        alive=tuple(i for i in range(obs.rules.n_players) if i != dead.player),
        deaths=(dead,),
        last_anchor=dead.player,
        public_events=(),
        pending_pk=(),
        messages=messages,
    )
    votes = dict(next(e.ballots for e in obs.public_events if e.kind == "vote"))
    result = {}
    for p in sorted(set(obs.alive) - teammates(obs)):
        i = next(
            i for i, m in enumerate(messages) if m.speaker == p and m.context == "day"
        )
        if messages[i].kind in ("report", "police"):
            continue
        v = as_civilian(base, p)
        expected = civil_actions(replace(v, messages=messages[: i + 1]), policy)
        actual = [
            (m.kind, m.target)
            for m in messages
            if m.speaker == p and m.kind in {"nominate", "accuse", "shortlist"}
        ]
        ordinary = explain(v, policy, retain=True)["target"]
        if expected != actual or votes[p] != ordinary:
            result[p] = [expected != actual, votes[p] != ordinary]
    return result


def release(obs, mode):
    """One ordinary spokesperson per day. Last words remain independent."""
    assert obs.role == Role.POLICE
    team = teammates(obs)
    order = [p for p in speech_order(obs) if p in team]
    claims = [
        m for m in obs.messages if m.day == obs.day and m.kind in ("report", "police")
    ]
    if any(m.speaker in team for m in claims):
        return False
    hit = any(c.is_mafia and c.target in obs.alive for c in obs.investigations)
    threatened = any(m.verdict and m.target in team for m in claims)
    first = obs.player == order[0]
    if mode == "never":
        return False
    if mode == "hit":
        return hit and first
    if mode == "urgent":
        return (hit and first) or threatened
    if mode == "reply":
        return bool(claims)
    if mode == "day3":
        return obs.day >= 3 and first
    if obs.day >= 2:
        return first
    if mode == "first":
        return first
    if mode == "last":
        return obs.player == order[-1]
    if mode == "day2":
        return False
    if mode == "hit1":
        return hit and first
    if mode == "guard":
        return (hit and first) or threatened
    raise ValueError(mode)


class Disclosure(Study):
    def __init__(self, cfg, seed, mode, hunter, mask="none", imitation=1):
        super().__init__(cfg, seed, "position", "combined", "M2")
        self.good = GoodPolicyV31(**cfg["good"])
        self.timing, self.hunter, self.mask = mode, hunter, mask
        self.force_nomination = self.force_ballot = (
            decision_rng(seed, 1, "v65_imitate").random() < imitation
        )
        self.claims = []
        self.chases = []
        self.traces = {}
        self.first_info = None
        self.hidden_votes = []
        self.speech_masks = 0
        self.cover_edits = 0
        self.day_one = None

    def message(self, obs, policy, rng, context="day", override=None):
        if (
            obs.role == Role.POLICE
            and obs.day == 1
            and context == "day"
            and self.first_info is None
        ):
            team = teammates(obs)
            prior = [
                m
                for m in obs.messages
                if m.kind in ("report", "police") and m.speaker not in team
            ]
            self.first_info = dict(
                leader=obs.player,
                dead_team=obs.deaths[0].player in team,
                hit=any(
                    c.is_mafia and c.target in obs.alive for c in obs.investigations
                ),
                prior=(
                    "threat"
                    if any(m.verdict and m.target in team for m in prior)
                    else "other" if prior else "none"
                ),
            )
        if (
            self.timing == "legacy"
            or obs.role != Role.POLICE
            or context == "last_words"
        ):
            m = super().message(obs, policy, rng, context, override)
        elif context == "day" and release(obs, self.timing):
            c = _latest_investigation(obs)
            m = Message(obs.player, "report", c.target, c.is_mafia, context, obs.day)
            self.audit_reports.append(m)
        else:
            m = cover(
                Message(obs.player, "pass", context=context, day=obs.day),
                self.seed,
                self.probability,
            )
        if obs.role == Role.POLICE and m.kind in ("police", "report"):
            self.claims.append([obs.day, context, obs.player, m.target, m.verdict])
        return m

    def after_speech(self, obs, policy, rng):
        if (
            self.mask != "none"
            and obs.day == 1
            and obs.role == Role.POLICE
            and not any(
                m.speaker == obs.player and m.kind in ("police", "report")
                for m in obs.messages
            )
        ):
            self.speech_masks += 1
            return after_speech(as_civilian(obs, obs.player), policy, rng)
        return super().after_speech(obs, policy, rng)

    def vote(self, obs, policy, rng, candidates=None):
        if obs.day == 1 and self.day_one is None:
            self.day_one = obs
        target = super().vote(obs, policy, rng, candidates)
        if (
            self.mask == "full"
            and obs.day == 1
            and obs.role == Role.POLICE
            and candidates is None
            and not any(
                m.speaker == obs.player and m.kind in ("report", "police")
                for m in obs.messages
            )
        ):
            proposal = explain(as_civilian(obs, obs.player), policy, retain=True)[
                "target"
            ]
            self.hidden_votes.append([obs.player, target, proposal])
            if proposal not in teammates(obs):
                self.cover_edits += int(target != proposal)
                self.ballots[1, False][obs.player] = target = proposal
        return target

    def choose_kill(self, obs, policy, rng):
        if obs.day == 0 or self.hunter == "position":
            return super().choose_kill(obs, policy, rng)
        known = set(obs.alive) - teammates(obs)
        public = sorted(
            {m.speaker for m in obs.messages if m.kind in ("police", "report")} & known
        )
        target = ReportTimingAPI.choose_kill(self, obs, policy, rng)
        if public:
            assert target in public
            method = "public"
        else:
            method = "position"
            if obs.day == 1:
                self.traces = signals(obs, self.good)
                if self.hunter == "read" and self.traces:
                    target = decision_rng(self.seed, 1, "v65_read").choice(
                        sorted(self.traces)
                    )
                    method = "read"
        assert target in known
        self.chases.append([obs.day + 1, method, target, public])
        self.nights[-1]["target"] = target
        return target
