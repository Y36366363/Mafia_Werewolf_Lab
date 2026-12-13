"""Use a timely public counter-nomination as a standalone civilian cue."""


def nomination_challenges(messages, pair):
    """Read Day 1 speech only, without inspecting the resulting ballots."""
    speeches = set()
    opportunities = set()
    witnesses = {claimant: [] for claimant in pair}
    for message in messages:
        if message.day != 1 or message.context != "day":
            continue
        actor, target = message.speaker, message.target
        if (message.kind == "report" and message.verdict is True
                and actor in witnesses and target not in pair and target not in speeches):
            opportunities.add((actor, target))
        if message.kind == "nominate" and (target, actor) in opportunities:
            if actor not in witnesses[target]:
                witnesses[target].append(actor)
        speeches.add(actor)
    return witnesses


class NominationReceiver:
    """Share the original eligibility gate, then apply P to the same legal calls."""

    def vote(self, obs, policy, rng, candidates=None):
        before = len(self.comparisons)
        fallback = super().vote(obs, policy, rng, candidates)
        if len(self.comparisons) == before:
            return fallback

        row = self.comparisons[-1]
        nominees = nomination_challenges(obs.messages, self.pair)
        row["nomination_only_challenges"] = nominees
        for claimant in self.pair:
            fulfilled = set(nominees[claimant]).intersection(row["ballot_only_challenges"][claimant])
            assert fulfilled == set(row["bundled_challenges"][claimant])
        if self.cue_receiver != "nomination_only":
            return fallback

        unchallenged = [claimant for claimant, voters in nominees.items() if not voters]
        source = unchallenged[0] if len(unchallenged) == 1 else None
        target = row["calls"][source] if source is not None else fallback
        row.update(challenges=nominees, supported=source, source=source, target=target)
        self.pilot_ballots[-1]["target"] = target
        return target
