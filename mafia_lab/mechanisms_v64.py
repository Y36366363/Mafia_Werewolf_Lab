"""v64 observation-local countervote, opening and second-night interventions."""

from dataclasses import replace

from .adaptive_counter_v49 import counter_options
from .coordination_v63 import Study
from .engine import Role, speech_order
from .policies import teammates
from .returning_sources_v47 import ReportTimingAPI, original_pair
from .simulation import decision_rng
from .strategies_v13 import _order_after
from .strategies_v16 import _best_victim


def day_reports(obs):
    return {
        m.speaker: m
        for m in obs.messages
        if m.kind == "report" and m.day == 1 and m.context == "day"
    }


def imitate(obs):
    """Imitate when no teammate has a downstream non-ally capable of a reply."""
    team = teammates(obs)
    order = speech_order(obs)
    return not any(
        p in team
        and m.verdict
        and m.target in order
        and m.target not in team
        and order.index(p) < order.index(m.target)
        for p, m in day_reports(obs).items()
    )


def single_choice(obs, row, receiver):
    other = row["supported"]
    challenged = next(p for p in row["calls"] if p != other)
    if receiver == "skip":
        return row["baseline"]
    if receiver == "context":
        report = day_reports(obs)[other]
        if not report.verdict or report.target == challenged:
            return row["calls"][other]
    if receiver not in {"context", "reverse"}:
        raise ValueError(receiver)
    return row["calls"][challenged]


def local_view(obs, player):
    if (
        obs.role != Role.MAFIA
        or player not in teammates(obs)
        or player not in obs.alive
    ):
        raise ValueError("live mafia only")
    assert not obs.investigations
    return replace(
        obs, player=player, teammates=tuple(sorted(teammates(obs) - {player}))
    )


def preference(obs, a, b, high):
    """Probability of preferring b. Both kills are non-allies."""
    if (
        obs.role != Role.MAFIA
        or obs.day != 1
        or not {a, b} <= set(obs.alive) - teammates(obs)
        or a == b
    ):
        raise ValueError("two distinct legal night-two candidates required")
    delta = _order_after(obs, b).index(obs.player) - _order_after(obs, a).index(
        obs.player
    )
    return high if delta > 0 else 1 - high if delta < 0 else 0.5


def team_plans(obs, seed, a, high):
    """Pre-exchange proposals and predictions. No communication in the forecasts."""
    team = sorted(teammates(obs).intersection(obs.alive))
    claims = [p for p in day_reports(obs) if p in obs.alive and p not in teammates(obs)]
    if len(team) < 2 or len(claims) != 1 or a == claims[0]:
        return None
    b = claims[0]
    prefs = [preference(local_view(obs, p), a, b, high) for p in team]
    draws = [decision_rng(seed, 1, "v64_private", p).random() for p in team]
    independent = [int(u < q) for u, q in zip(draws, prefs)]
    shared = [int(draws[0] < q) for q in prefs]
    # Each forecaster derives a peer's distribution from the known seat map.
    forecasts = []
    for i, p in enumerate(team):
        view = local_view(obs, p)
        for j, t in enumerate(team):
            if p == t:
                continue
            q = preference(local_view(view, t), a, b, high)
            forecasts.append([i, j, int(draws[i] < q), q])

    def majority(v):
        return v[0] if 2 * sum(v) == len(v) else int(2 * sum(v) > len(v))

    # One private round of cheap talk: announce original proposal, then
    # all adopt the claimant if any member requests it.
    messages = list(independent)
    choices = dict(
        captain=independent[0],
        independent=majority(independent),
        shared=majority(shared),
        talk=max(messages),
    )
    return dict(
        team=team,
        a=a,
        b=b,
        prefs=prefs,
        private=independent,
        common=shared,
        forecasts=forecasts,
        choices=choices,
    )


def masked(obs):
    return replace(
        obs,
        public_events=tuple(e for e in obs.public_events if e.kind != "role_reveal"),
    )


class Mechanisms(Study):
    def __init__(
        self,
        base,
        cfg,
        seed,
        night="position",
        op="combined",
        receiver="M2",
        disclosure="none",
        start="base",
        alternate=False,
    ):
        super().__init__(
            base,
            seed,
            night,
            "original" if op == "selective" else op,
            "N" if receiver == "N" else "M2",
        )
        self.cfg, self.op, self.v64_receiver = cfg, op, receiver
        self.disclosure, self.start, self.v64_alternate = disclosure, start, alternate
        self.first_obs = None
        self.plans = None
        self.forced = []
        self.replacements = []
        self.vote_pool = []
        self.compare_votes = []

    def after_speech(self, obs, policy, rng):
        if self.op == "selective" and counter_options(obs):
            self.force_nomination = self.force_ballot = imitate(obs)
            if self.force_nomination:
                self.forced.append(obs.player)
        return super().after_speech(obs, policy, rng)

    def choose_kill(self, obs, policy, rng):
        if self.disclosure == "good":
            obs = masked(obs)
        if obs.day == 0 and self.start in ("random_kill", "both"):
            policy = replace(policy, kill_mode="random")
        if obs.day != 1 or self.night != "position":
            return super().choose_kill(obs, policy, rng)
        # Pick the actual victim before preparing the night-two bluff.
        ReportTimingAPI.choose_kill(self, obs, policy, rng)
        a = _best_victim(obs, "safe_late", decision_rng(self.seed, 1, "v54_kill_tie"))
        self.plans = team_plans(obs, self.seed, a, self.cfg["probability_later"])
        target = self.plans["b"] if self.v64_alternate else a
        self.nights[-1]["target"] = target
        self.entering_pair = original_pair(obs)
        if self.entering_pair and target not in self.entering_pair:
            self.pair = self.entering_pair
            source = next((p for p in self.pair if p in teammates(obs)), None)
            if source is not None:
                self.prepare_bluff(obs, source, target, rng)
        return target

    def vote(self, obs, policy, rng, candidates=None):
        if self.disclosure == "mafia" and obs.role != Role.MAFIA:
            obs = masked(obs)
        if obs.day == 1 and self.first_obs is None:
            self.first_obs = obs
        if self.op == "selective" and obs.day == 1 and obs.role == Role.MAFIA:
            self.force_ballot = obs.player in self.forced
        before = len(self.comparisons)
        target = super().vote(obs, policy, rng, candidates)
        if obs.day == 1 and candidates is None and obs.role == Role.CIVILIAN:
            row = self.candidate_votes[-1]
            assert row["player"] == obs.player
            pool = row["expanded_pool"]
            if len(pool) > 1 and target in pool and not row["known_bad"]:
                self.vote_pool.append([obs.player, pool, target])
                if self.start in ("lottery", "both"):
                    draw = decision_rng(self.seed, 1, "v64_d1_vote", obs.player)
                    new = draw.choice(pool)
                    if new != target:
                        self.replacements.append([obs.player, target, new])
                    target = new
        if len(self.comparisons) > before:
            row = self.comparisons[-1]
            if row["supported"] is not None and self.v64_receiver not in {"M2", "N"}:
                assert self.disclosure == "none"
                target = single_choice(obs, row, self.v64_receiver)
            self.compare_votes.append([obs.player, row["baseline"], target])
        self.ballots[obs.day, candidates is not None][obs.player] = target
        return target
