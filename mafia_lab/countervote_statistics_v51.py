"""Seed-paired win-rate contrasts for the countervote component comparison."""

from collections import Counter


OPPONENTS = ("original", "always")
COMPARISONS = {
    "ballot_only_minus_neutral": ("ballot_only", "neutral"),
    "bundled_minus_neutral": ("challenge", "neutral"),
    "bundled_minus_ballot_only": ("challenge", "ballot_only"),
}


def _binomial_bounds(count, n, tail_alpha):
    from scipy.stats import beta

    lower = float(beta.ppf(tail_alpha, count, n - count + 1)) if count else 0.0
    upper = float(beta.ppf(1 - tail_alpha, count + 1, n - count)) if count < n else 1.0
    return lower, upper


def _contrast(differences, max_magnitude, tail_alpha):
    # E[D] is the sum over k of Pr(D >= k) - Pr(D <= -k). Each probability
    # uses a binomial interval, including when that outcome did not occur.
    n = len(differences)
    distribution = Counter(differences)
    thresholds = {}
    lower = upper = 0.0
    for k in range(1, max_magnitude + 1):
        positive = sum(v for d, v in distribution.items() if d >= k)
        negative = sum(v for d, v in distribution.items() if d <= -k)
        positive_ci = _binomial_bounds(positive, n, tail_alpha)
        negative_ci = _binomial_bounds(negative, n, tail_alpha)
        lower += positive_ci[0] - negative_ci[1]
        upper += positive_ci[1] - negative_ci[0]
        thresholds[str(k)] = dict(
            positive=positive, negative=negative,
            positive_ci=list(positive_ci), negative_ci=list(negative_ci),
        )
    return dict(
        n=n, mean=sum(differences) / n,
        signed_sum=sum(differences),
        histogram={str(k): distribution[k] for k in range(-max_magnitude, max_magnitude + 1)},
        ci_simultaneous=[max(-max_magnitude, lower), min(max_magnitude, upper)],
        thresholds=thresholds,
    )


def summarize_outcomes(groups, equivalence_margin=0.01):
    """Use 95% joint bounds for six pair effects and three paired interactions."""
    # Six [-1, 1] contrasts have two tail probabilities each and the three
    # [-2, 2] interactions have four each. The union bound does not require
    # independence between different contrasts evaluated on the same seeds.
    probability_count = 2 * len(COMPARISONS) * len(OPPONENTS) + 4 * len(COMPARISONS)
    tail_alpha = 0.05 / (2 * probability_count)
    effects = {opponent: {} for opponent in OPPONENTS}
    interactions = {}
    for name, (higher, lower) in COMPARISONS.items():
        by_opponent = {
            opponent: [group[f"{opponent}_{higher}"]["win"] - group[f"{opponent}_{lower}"]["win"]
                       for group in groups]
            for opponent in OPPONENTS
        }
        for opponent, differences in by_opponent.items():
            effects[opponent][name] = _contrast(differences, 1, tail_alpha)
        attenuation = [original - always for original, always in
                       zip(by_opponent["original"], by_opponent["always"], strict=True)]
        interactions[name] = _contrast(attenuation, 2, tail_alpha)

    replacement = {}
    for opponent, contrasts in effects.items():
        lower, upper = contrasts["bundled_minus_ballot_only"]["ci_simultaneous"]
        replacement[opponent] = dict(
            ballot_only_noninferior=upper < equivalence_margin,
            equivalent=lower > -equivalence_margin and upper < equivalence_margin,
            bundle_advantage_exceeds_margin=lower > equivalence_margin,
        )
    return dict(
        method="Paired signed tails, Clopper-Pearson marginal bounds with Bonferroni",
        confidence=0.95, probability_count=probability_count, tail_alpha=tail_alpha,
        rates_unit="proportion", interactions_direction="original minus always",
        equivalence_margin=equivalence_margin, effects=effects,
        interactions=interactions, replacement=replacement,
    )
