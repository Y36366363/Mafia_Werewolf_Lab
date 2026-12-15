from itertools import permutations
import json

import pytest

from workshop.countervotes import audit_regret_v58 as regret

pytest.importorskip("scipy")
from scipy.stats import binomtest


def test_benchmark_selects_a_fixed_rule_per_script_and_preserves_ties():
    # A per-deal oracle wins twice, but every fixed receiver wins exactly once.
    split = [dict(N=1, B=1, P=0, M=0), dict(N=0, B=0, P=1, M=1)]
    tied = regret.summarize_script(split)
    assert tied["best_rules"] == list(regret.RULES)
    assert all(cell["net_wins"] == 0 for cell in tied["regret"].values())
    assert tied["pairs"]["N-B"]["ci_pp"][1] > 0
    assert tied["pairs"]["N-M"]["left_only"] == tied["pairs"]["N-M"]["right_only"] == 1

    other = [dict(N=0, B=0, P=0, M=1)] * 2
    block = regret.summarize_block({"split": split, "other": other})
    assert block["minimizers"] == ["M"]
    assert block["maximum_regret"]["B"]["pp"] == 100
    assert block["maximum_regret"]["M"]["pp"] == 0


def test_projected_intervals_against_all_ordered_binomial_comparisons():
    result = regret.audit()
    reference = json.loads((regret.HERE / "results/regret_v58.json").read_text())
    assert result["discordance_probabilities"] == 96
    for version, night in regret.BLOCKS.items():
        samples, _, _ = regret.read_archive(version)
        block = result["blocks"][night]
        archived = reference["blocks"][night]
        assert block["openings_sha256"] == archived["openings_sha256"]
        endpoints = {r: [(0, 0)] for r in regret.RULES}
        for name, games in samples.items():
            for rule, alternative in permutations(regret.RULES, 2):
                up = sum(g[alternative] > g[rule] for g in games)
                down = sum(g[alternative] < g[rule] for g in games)
                pair = block["scripts"][name]["pairs"].get(f"{alternative}-{rule}")
                if pair:
                    assert (pair["left_only"], pair["right_only"]) == (up, down)
                pos, neg = [binomtest(count, len(games)).proportion_ci(1 - 0.05 / 96)
                            for count in (up, down)]
                bounds = (100 * (pos.low - neg.high), 100 * (pos.high - neg.low))
                if pair:
                    assert pair["ci_pp"] == pytest.approx(bounds, abs=1e-8)
                endpoints[rule].append(bounds)
        for rule, intervals in endpoints.items():
            projected = [max(column) for column in zip(*intervals)]
            assert block["maximum_regret"][rule]["ci_pp"] == pytest.approx(projected, abs=1e-8)
            assert archived["maximum_regret"][rule]["ci_pp"] == pytest.approx(projected, abs=1e-8)
