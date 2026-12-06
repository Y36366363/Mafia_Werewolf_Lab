"""Compare Day 1 ballots with the existing speech-backed countervote cue."""

from .response_cost_v50 import ResponseCostAPI


def day_one_challenges(obs, pair):
    """Return legal reply opportunities and witnesses who cast the first ballot."""
    first_turn = {}
    reports = []
    for index, message in enumerate(obs.messages):
        if message.day != 1 or message.context != 'day':
            continue
        first_turn.setdefault(message.speaker, index)
        if (message.kind == 'report' and message.verdict is True
                and message.speaker in pair and message.target not in pair):
            reports.append((index, message.speaker, message.target))

    first_ballot = next((dict(event.ballots) for event in obs.public_events
                         if event.day == 1 and event.kind == 'vote'), {})
    opportunities = {source: [] for source in pair}
    challenges = {source: [] for source in pair}
    for index, source, target in reports:
        turn = first_turn.get(target)
        if turn is None or index >= turn or target in opportunities[source]:
            continue
        opportunities[source].append(target)
        if first_ballot.get(target) == source:
            challenges[source].append(target)
    return opportunities, challenges


class CountervoteComponentsAPI(ResponseCostAPI):
    def __init__(self, cooperation, relay, q, pace, receiver):
        super().__init__(cooperation, relay, q, pace,
                         'neutral' if receiver == 'ballot_only' else receiver)
        self.components_receiver = receiver

    def vote(self, obs, policy, rng, candidates=None):
        before = len(self.comparisons)
        ordinary = super().vote(obs, policy, rng, candidates)
        if len(self.comparisons) == before:
            return ordinary

        row = self.comparisons[-1]
        opportunities, ballot_only = day_one_challenges(obs, self.pair)
        bundled = row['challenges']
        assert all(set(bundled[source]) <= set(ballot_only[source]) for source in self.pair)
        row.update(opportunities=opportunities, ballot_only_challenges=ballot_only,
                   bundled_challenges=bundled)
        if self.components_receiver != 'ballot_only':
            return ordinary

        unchallenged = [source for source in self.pair if not ballot_only[source]]
        supported = unchallenged[0] if len(unchallenged) == 1 else None
        target = row['calls'][supported] if supported is not None else ordinary
        row.update(challenges=ballot_only, supported=supported, source=supported, target=target)
        self.pilot_ballots[-1]['target'] = target
        return target
