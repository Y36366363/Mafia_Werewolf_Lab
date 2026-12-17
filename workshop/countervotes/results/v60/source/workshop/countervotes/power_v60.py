"""Pre-run planning scenarios for four simultaneous paired risk differences."""
import json
from pathlib import Path

import numpy as np
from scipy.stats import binom

HERE = Path(__file__).resolve().parent


def power(n, gain, loss, pilot_n, tail):
    # Positive lower bound iff the exact conditional interval excludes 1/2.
    rate = (gain + loss) / pilot_n
    positive = gain / (gain + loss)
    flips = np.arange(int(binom.ppf(1 - 1e-13, n, rate)) + 1)
    cutoff = binom.isf(tail, flips, 0.5)
    return float(binom.pmf(flips, n, rate) @ binom.sf(cutoff, flips, positive))


def plan(cfg):
    pilot = json.loads((HERE / "results/v59_votes.json").read_text())
    n0 = json.loads((HERE / "results/v59/manifest.json").read_text())["openings"]
    tail = (1 - cfg["confidence"]) * cfg["conditional_error_share"] / 8
    estimates = {}
    for night in cfg["night_policies"]:
        groups = pilot[night]["combined"]
        inside, outside = groups["within_calls"], groups["outside_or_abstain"]
        # Outside the calls M2 would retain M0, reversing the old M1-minus-M0 sign.
        for comparator, gains, losses in (
            ("M0", inside["loss_to_win"], inside["win_to_loss"]),
            ("M1", outside["win_to_loss"], outside["loss_to_win"]),
        ):
            sizes = {str(n): power(n, gains, losses, n0, tail) for n in cfg["planning_sizes"]}
            estimates[f"{night}_M2_minus_{comparator}"] = dict(
                proxy_gains=gains, proxy_losses=losses, marginal_power=sizes)
    return dict(pilot_n=n0, conditional_tail=tail, scenarios=estimates)


if __name__ == "__main__":
    print(json.dumps(plan(json.loads((HERE / "experiment_v60.json").read_text())), indent=2))
