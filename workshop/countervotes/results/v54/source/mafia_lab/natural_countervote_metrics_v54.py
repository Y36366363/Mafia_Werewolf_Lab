"""Seed-paired effects and natural decision coverage for the v54 night policies."""

from scipy.stats import binomtest

from .countervote_statistics_v51 import COMPARISONS, OPPONENTS, _contrast


RECEIVERS = ("neutral", "ballot_only", "challenge")
ACTIVE_RECEIVERS = RECEIVERS[1:]


def _proportion(count, n):
    if not n:
        return {"count": count, "n": n, "rate": None, "ci95": None}
    bounds = binomtest(count, n).proportion_ci()
    return {"count": count, "n": n, "rate": count / n, "ci95": [bounds.low, bounds.high]}


def _describe_coverage(openings):
    n = len(openings)
    paired = sum(row["day1_pair"] for row in openings)
    survived = sum(row["survives"] for row in openings)
    eligible = sum(row["eligible"] for row in openings)
    counters = {
        "day1_pair": _proportion(paired, n),
        "survives": _proportion(survived, n),
        "survives_given_day1_pair": _proportion(survived, paired),
        "eligible": _proportion(eligible, n),
        "eligible_given_survives": _proportion(eligible, survived),
    }
    for key in ("changed", "triggered"):
        if key not in openings[0]:
            continue
        counts = {name: sum(row[key][name] for row in openings) for name in ACTIVE_RECEIVERS}
        counters[key] = {name: _proportion(count, n) for name, count in counts.items()}
        counters[f"{key}_given_survives"] = {
            name: _proportion(count, survived) for name, count in counts.items()
        }
    return counters


def _arm_effects(openings, tail_alpha):
    n = len(openings)
    wins = {name: sum(row["wins"][name] for row in openings) for name in RECEIVERS}
    effects = {}
    for contrast, (higher, lower) in COMPARISONS.items():
        delta = [row["wins"][higher] - row["wins"][lower] for row in openings]
        effects[contrast] = _contrast(delta, 1, tail_alpha) if n else None
    return {"n": n, "wins": wins, "effects": effects}


def _interactions(rows, tail_alpha):
    contrasts = {}
    for contrast, (higher, lower) in COMPARISONS.items():
        delta = [
            (row["original"]["wins"][higher] - row["original"]["wins"][lower])
            - (row["always"]["wins"][higher] - row["always"]["wins"][lower])
            for row in rows
        ]
        contrasts[contrast] = _contrast(delta, 2, tail_alpha) if rows else None
        if contrast == "bundled_minus_ballot_only":
            # Protection is attenuation(ballot only) minus attenuation(bundle).
            contrasts["nomination_protection"] = (
                _contrast([-value for value in delta], 2, tail_alpha) if rows else None
            )
    return contrasts


def _same_surviving_pair(row):
    original, always = (row[name] for name in OPPONENTS)
    return (
        original["survives"] and always["survives"]
        and original.get("pair") == always.get("pair")
    )


def summarize_mode(rows, mode_count=3):
    """Describe one mode and budget multiplicity across the full v54 design.

    Both the all-opening and conditional families include six receiver
    contrasts and three interactions. Selection for each conditional within-
    opponent contrast is based on that opponent's naturally surviving pair.
    The interactions use only openings where the same pair survives both
    opponents. Nomination protection is a sign reversal of one interaction.
    Coverage intervals are marginal Clopper–Pearson intervals.
    """
    assert rows and mode_count > 0
    assert len({row["seed"] for row in rows}) == len(rows)
    # For each family, 6 effects use 2 binomial bounds and 3 interactions
    # use 4. Count the two tails, both families, and all knife modes.
    probability_count = 2 * mode_count * (6 * 2 + 3 * 4)
    tail_alpha = 0.05 / (2 * probability_count)
    summary = {
        "n": len(rows),
        "probability_count": probability_count,
        "tail_alpha": tail_alpha,
        "opponents": {},
    }
    for opponent in OPPONENTS:
        openings = [row[opponent] for row in rows]
        for row in openings:
            assert row["day1_pair"] or not row["survives"]
            assert row["survives"] or not row["eligible"]
            for name in ACTIVE_RECEIVERS:
                assert row["eligible"] or not row["changed"][name]
                assert row["changed"][name] or row["wins"][name] == row["wins"]["neutral"]
        conditional = [row for row in openings if row["survives"]]
        summary["opponents"][opponent] = {
            "coverage": _describe_coverage(openings),
            "all_openings": _arm_effects(openings, tail_alpha),
            "conditional_survivors": _arm_effects(conditional, tail_alpha),
        }
    shared = [row for row in rows if _same_surviving_pair(row)]
    summary["shared_survivors"] = _proportion(len(shared), len(rows))
    summary["all_openings_interactions"] = _interactions(rows, tail_alpha)
    summary["shared_survivor_interactions"] = _interactions(shared, tail_alpha)
    return summary
