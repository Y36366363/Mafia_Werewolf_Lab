import pytest

from mafia_lab.countervote_statistics_v51 import summarize_outcomes
from mafia_lab.source_advice_experiment_v25 import exact_paired_interval


def row(*outcomes):
    arms = ("original_neutral", "original_ballot_only", "original_challenge",
            "always_neutral", "always_ballot_only", "always_challenge")
    return {arm: {"win": win} for arm, win in zip(arms, outcomes, strict=True)}


def test_interaction_uses_direct_seed_level_contrasts():
    groups = [
        row(0, 0, 1, 0, 1, 0),
        row(0, 1, 0, 0, 1, 1),
        row(0, 0, 1, 0, 0, 1),
    ]
    result = summarize_outcomes(groups)
    name = "bundled_minus_ballot_only"
    interaction = result["interactions"][name]
    assert interaction["histogram"] == {"-2": 0, "-1": 1, "0": 1, "1": 0, "2": 1}
    assert interaction["signed_sum"] == 1
    assert interaction["mean"] == pytest.approx(1 / 3)
    assert result["probability_count"] == 24
    expected = [group["original_ballot_only"]["win"] for group in groups]
    observed = [group["original_challenge"]["win"] for group in groups]
    reference = exact_paired_interval(expected, observed, family=12)
    assert result["effects"]["original"][name]["ci_simultaneous"] == pytest.approx(
        reference["ci_simultaneous"]
    )


def test_zero_sample_difference_is_not_sufficient_for_equivalence():
    tied = row(1, 1, 1, 0, 0, 0)
    small = summarize_outcomes([tied] * 96)["replacement"]["original"]
    large = summarize_outcomes([tied] * 3_000)["replacement"]["original"]
    assert not small["equivalent"] and not small["ballot_only_noninferior"]
    assert large["equivalent"] and large["ballot_only_noninferior"]
