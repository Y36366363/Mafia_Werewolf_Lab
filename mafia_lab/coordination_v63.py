"""Cross-size transfer of workshop receivers with public death records."""

from dataclasses import replace

from .coordination_v61 import disclosed
from .countervote_components_v51 import CountervoteComponentsAPI
from .countervote_factorial_v55 import FACTORS, FactorialCountervote
from .engine import Role, speech_order
from .natural_kill_policies_v54 import choose_natural_target
from .nomination_receiver_v56 import NominationReceiver
from .policies import teammates
from .returning_sources_v47 import ReportTimingAPI, original_pair
from .simulation import decision_rng
from .strategies_v20 import private_bad


def cover(msg, seed, probability):
    """Use a separate key so a cover draw cannot perturb the policy RNG."""
    if probability is None or msg.kind not in {"pass", "civilian"}:
        return msg
    draw = decision_rng(seed, msg.day, "v63_cover_" + msg.context, msg.speaker).random()
    return replace(msg, kind="pass" if draw < probability else "civilian")


def pass_pool(obs):
    if obs.role != Role.MAFIA or obs.day != 1:
        raise ValueError("second-night mafia observation required")
    return sorted(
        {
            m.speaker
            for m in obs.messages
            if m.context == "day"
            and m.day == 1
            and m.kind == "pass"
            and m.speaker in obs.alive
            and m.speaker not in teammates(obs)
        }
    )


def reveal_vote(obs, ordinary, candidates):
    """Apply only public logical implications under truthful officers/no civilian bluff."""
    roles = disclosed(obs)
    if not roles:
        return ordinary
    legal = set(obs.alive if candidates is None else candidates) - {obs.player}
    if private_bad(obs) & legal:
        return ordinary
    hits, clears = set(), set()
    for m in obs.messages:
        if m.kind != "report":
            continue
        if roles.get(m.speaker) == Role.POLICE:
            (hits if m.verdict else clears).add(m.target)
        if m.target in roles and m.verdict != (roles[m.target] == Role.MAFIA):
            hits.add(m.speaker)
    if hits & legal:
        return next(p for p in speech_order(obs) if p in hits & legal)
    if ordinary in clears:
        return next((p for p in speech_order(obs) if p in legal - clears), None)
    return ordinary


def reveal_kill(obs, target, rng):
    """Police never intentionally vote teammates. Filter only after Night 2."""
    if obs.day < 2:
        return target
    officers = {p for p, r in disclosed(obs).items() if r == Role.POLICE}
    excluded = {
        p
        for e in obs.public_events
        if e.kind in {"vote", "pk_vote"}
        for p, t in e.ballots
        if t in officers
    }
    if target not in excluded:
        return target
    pool = sorted(set(obs.alive) - teammates(obs) - excluded)
    return rng.choice(pool) if pool else target


def fallback_pool(obs, candidates):
    team = teammates(obs)
    pool = tuple(
        p for p in (obs.alive if candidates is None else candidates) if p not in team
    )
    if len(pool) < 2 or len(team.intersection(obs.alive)) < 2:
        return ()
    if any(
        m.day == obs.day
        and m.speaker in team
        and m.kind in {"accuse", "report"}
        and m.target in pool
        for m in obs.messages
    ):
        return ()
    return pool


class Study(NominationReceiver, FactorialCountervote, CountervoteComponentsAPI):
    """v54 natural kill, v55 imitation, v56 matching and v60 selective fallback."""

    def __init__(
        self,
        cfg,
        seed,
        night,
        opponent,
        receiver="M2",
        *,
        shared=False,
        mafia_draw=None,
        attack=False,
        legacy=False,
    ):
        super().__init__(
            cfg["cooperation"],
            cfg["relay"],
            cfg["q"],
            "original",
            "neutral" if receiver == "N" else "challenge",
        )
        self.seed, self.night, self.transfer_receiver = seed, night, receiver
        # v54 sets this inherited field to the night policy name. This
        # keeps a succession claim bare unless the v43 copier adds a report.
        self.mode = night
        self.probability = None if legacy else cfg["cover_probability"]
        self.shared, self.mafia_draw, self.attack = shared, mafia_draw, attack
        self.force_nomination, self.force_ballot = FACTORS[opponent]
        self.counter_plans, self.responses = {}, []
        self.cue_receiver = self.components_receiver
        self.entering_pair = ()
        self.options, self.changed_vote, self.changed_kill = [], 0, 0
        self.draws, self.team_draws = [], []
        self.ballots = {}
        self.speech = []
        self.audit_reports = []

    def message(self, obs, policy, rng, context="day", override=None):
        msg = super().message(obs, policy, rng, context, override)
        if (
            msg.kind == "police"
            and msg.target is not None
            and type(msg.verdict) is bool
        ):
            msg = replace(msg, kind="report")
        msg = cover(msg, self.seed, self.probability)
        if msg.kind == "report":
            self.audit_reports.append(msg)
        if obs.day == 1 and context == "day":
            self.speech.append((obs.player, msg.kind))
        return msg

    def choose_kill(self, obs, policy, rng):
        target = ReportTimingAPI.choose_kill(self, obs, policy, rng)
        if obs.day != 1:
            result = reveal_kill(obs, target, rng)
            self.changed_kill += int(result != target)
            self.nights[-1]["target"] = result
            return result
        self.options = pass_pool(obs)
        draw = decision_rng(self.seed, 1, "v54_kill_tie")
        team = teammates(obs)
        if self.attack and self.options:
            target = draw.choice(self.options)
        elif self.night == "uniform":
            target = draw.choice(sorted(set(obs.alive) - team))
        else:
            target = choose_natural_target(obs, target, self.night, draw)
        self.nights[-1]["target"] = target
        self.entering_pair = original_pair(obs)
        if self.entering_pair and target not in self.entering_pair:
            self.pair = self.entering_pair
            source = next((p for p in self.pair if p in team), None)
            if source is not None:
                self.prepare_bluff(obs, source, target, rng)
        return target

    def vote(self, obs, policy, rng, candidates=None):
        before = len(self.comparisons)
        target = super().vote(obs, policy, rng, candidates)
        pk = candidates is not None
        if obs.role == Role.CIVILIAN:
            if len(self.comparisons) > before:
                row = self.comparisons[-1]
                calls = [row["calls"][s] for s in sorted(self.pair)]
                if all(row["bundled_challenges"][p] for p in self.pair):
                    row["double"] = True
                    if self.transfer_receiver == "M2" and target in calls:
                        actor = (
                            self.draws[0][0]
                            if self.shared and self.draws
                            else obs.player
                        )
                        index = decision_rng(
                            self.seed, 2, "v59_individual_fallback", actor
                        ).randrange(2)
                        self.draws.append((obs.player, index))
                        target = calls[index]
            result = reveal_vote(obs, target, candidates)
            self.changed_vote += int(result != target)
            target = result
        if obs.role == Role.MAFIA:
            forced = (
                obs.day == 1
                and not pk
                and self.force_ballot
                and obs.player in self.counter_plans
            )
            pool = () if forced else fallback_pool(obs, candidates)
            if pool:
                self.team_draws.append((obs.day, pk, obs.player))
                if self.mafia_draw:
                    actor = (
                        min(teammates(obs).intersection(obs.alive))
                        if self.mafia_draw == "S"
                        else obs.player
                    )
                    target = decision_rng(
                        self.seed, obs.day, "v63_pk" if pk else "v63_vote", actor
                    ).choice(pool)
            assert target is None or target not in teammates(obs)
        if obs.role == Role.POLICE:
            assert target is None or target not in teammates(obs)
        self.ballots.setdefault((obs.day, pk), {})[obs.player] = target
        return target
