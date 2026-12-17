# Selective randomization under conflicting public evidence

[Protocol and replication commands](../../protocol_v60.md) · [Power scenarios](../power_v60.json) · [Summary](summary.json) · [Paired rows](openings.json.gz) · [Cases](cases.json.gz)

On two matching challenges, M0 follows the baseline, M1 randomizes between
the two legal recommendations, and M2 randomizes only if the voter's
current baseline choice falls within those recommendations. Otherwise M2
retains that choice. An individual draw is independent across voters and
paired across arms for the same voter and opening.

## Combined imitation

All 16,384 openings contribute to each paired comparison. Gains are town
win-rate changes in percentage points with simultaneous 95% bounds over
four comparisons. Reversals are losses becoming wins / wins becoming losses.

| Night 2 | Comparison | Reversals | Gain [95% bounds] |
|---|---|---:|---:|
| Position | M2 vs M0 | 326 / 20 | +1.868 [1.437, 2.324] |
| Position | M2 vs M1 | 56 / 7 | +0.299 [0.127, 0.517] |
| Uniform | M2 vs M0 | 227 / 113 | +0.696 [0.345, 1.130] |
| Uniform | M2 vs M1 | 35 / 19 | +0.098 [-0.035, 0.298] |

M2 improved on M0 under both night policies. Only Position established
an incremental improvement over M1. Under Uniform, the observed gain over
M1 was smaller than the planning scenario and its interval includes zero.
The study did not test equality of effects across night policies.

## Decision audit

In these scripts, every retained outside vote targeted one of the two
claimants. This limits generalization to arbitrary third targets.
Across both opponents and both night policies, 9,471 of 20,739 eligible
decisions observed an earlier civilian ballot that differed from the
corresponding M0 ballot. The baseline choice computed on the live M2
prefix always agreed with the corresponding M0 choice. These are repeated
decisions within paired openings.

An exploratory runoff check found that 43 of the 56 Position wins recovered
from M1 under Combined involved a Day 2 runoff under M2 alone. The Uniform
count was 27 of 35. Runoff status is an outcome of the intervention and
these conditional counts do not establish a separate causal effect.

The [independent audit](../../audit_selective_v60.py) reconstructs draws,
checks prefixes and recomputes all confidence bounds with SciPy's exact
binomial intervals. Compare against the [audit output](../v60_decisions.json)
from the repository root.

~~~sh
python workshop/countervotes/audit_selective_v60.py > /tmp/v60-decisions.json
diff -u workshop/countervotes/results/v60_decisions.json /tmp/v60-decisions.json
~~~
