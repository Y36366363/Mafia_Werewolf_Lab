"""Independent speech and ballot interventions at the existing response slot."""

from .adaptive_counter_v49 import counter_options
from .countervote_statistics_v51 import _contrast
from .engine import Message
from .natural_countervote_metrics_v54 import ACTIVE_RECEIVERS

OPPONENTS = ("original", "nomination", "ballot", "combined")
FACTORS = dict(zip(OPPONENTS, ((False, False), (True, False), (False, True), (True, True))))
# Positive simple effects mean that turning on the script attenuates the cue gain.
CONTRASTS = {
    "nomination_without_ballot": (1, -1, 0, 0),
    "ballot_without_nomination": (1, 0, -1, 0),
    "nomination_with_ballot": (0, 0, 1, -1),
    "ballot_with_nomination": (0, 1, 0, -1),
    "joint_minus_sum": (-1, 1, 1, -1),
}


class FactorialCountervote:
    """Mixin applied before the v54 natural continuation, with v49 forcing off."""

    def after_speech(self, obs, policy, rng):
        inherited = super().after_speech(obs, policy, rng)
        options = counter_options(obs)
        if not options:
            return inherited
        source = options[-1]
        accusation = max(i for i, msg in enumerate(obs.messages)
                         if msg.day == 1 and msg.context == "day" and msg.kind == "report"
                         and msg.speaker == source and msg.target == obs.player and msg.verdict)
        self.counter_plans[obs.player] = source, accusation
        if not self.force_nomination:
            return inherited
        parts = inherited if isinstance(inherited, tuple) else (inherited,)
        return (*(part for part in parts if part is not None and part.kind != "nominate"),
                Message(obs.player, "nominate", source, context="day", day=1))

    def vote(self, obs, policy, rng, candidates=None):
        ordinary = super().vote(obs, policy, rng, candidates)
        if obs.day != 1 or candidates is not None or obs.player not in self.counter_plans:
            return ordinary
        source, accusation = self.counter_plans[obs.player]
        assert source in obs.alive and source != obs.player
        nominated = any(msg.day == 1 and msg.context == "day" and msg.kind == "nominate"
                        and msg.speaker == obs.player and msg.target == source
                        for msg in obs.messages[accusation+1:])
        target = source if self.force_ballot else ordinary
        self.responses.append(dict(actor=obs.player, source=source, nominated=nominated,
                                   ordinary=ordinary, target=target))
        return target


def receiver_gain(arm, receiver):
    return arm["wins"][receiver] - arm["wins"]["neutral"]


def factorial_effects(rows, tail_alpha=None):
    effects = {}
    for receiver in ACTIVE_RECEIVERS:
        gains = [tuple(receiver_gain(row["arms"][arm], receiver) for arm in OPPONENTS)
                 for row in rows]
        effects[receiver] = {}
        for name, coefficients in CONTRASTS.items():
            values = [sum(coef * gain for coef, gain in zip(coefficients, g, strict=True))
                      for g in gains]
            if not values:
                effect = None
            elif tail_alpha is None:
                effect = dict(n=len(values), mean=sum(values) / len(values), signed_sum=sum(values))
            else:
                effect = _contrast(values, sum(map(abs, coefficients)), tail_alpha)
            effects[receiver][name] = effect
    return effects
