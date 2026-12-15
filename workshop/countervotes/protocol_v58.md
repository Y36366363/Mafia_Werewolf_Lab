# Choosing a fixed countervote rule under uncertain imitation

This exploratory analysis reuses the complete [Position](protocol_v56.md)
and [Uniform](protocol_v57.md) archives. The question arose after inspection
of both factorial results. Each block has 8,192 distinct openings. Within a
block the same opening supplies all 16 outcomes. No new deals or policy
search enter this analysis.

## Decision and benchmark

Before play, civilians collectively adopt one fixed rule. N uses the baseline,
B checks the accused player's first counterballot, P checks a timely public
counter-nomination, and M requires both actions by that player against the
same claimant. For each night policy separately, the unknown mafia script
is Original, Nomination, Ballot or Combined. An action can occur naturally
when its imitation switch is off.

Write W(r,a) for the town win probability with rule r and script a. A
benchmark that knows a chooses one fixed rule for all openings facing a.
It has no access to a particular deal, seed or realized outcome. For each
rule compute

    R(r) = max over scripts a and fixed alternatives s of [W(s,a) - W(r,a)].

The empirical version first averages each cell over all its openings,
including games where the two claimants cannot return. Ties count as zero
loss against that alternative. The reported minimizers are the rules with
the smallest maximum regret among these four pure choices. The objective
measures opportunity cost. A rule that maximizes the worst absolute win
rate can differ. Randomized mixtures and adaptive adversaries lie outside
the choice set.

## Paired uncertainty

For each of 2 blocks, 4 scripts and 6 unordered rule pairs, count openings
where just the left rule wins and openings where just the right rule wins.
The difference in these two probabilities equals the difference in town
win rates. Use one family across all 48 comparisons. Each of 96 discordance
probabilities receives a two-sided Clopper-Pearson interval with tail
probability 0.05 / 192. This Bonferroni construction permits dependence
across comparisons and assumes independent openings within each block.

For a left-minus-right contrast use [L(left only) - U(right only),
U(left only) - L(right only)]. Reverse direction by negating and exchanging
the endpoints. For each fixed r, take the maximum of all lower bounds and
the maximum of all upper bounds for switching from r to s across scripts.
Include r itself with interval [0, 0]. On simultaneous coverage of the
pair differences, monotonicity of the maximum covers all eight regrets.
The sample maximizer need not determine either endpoint. A zero observed
count still has a positive upper bound.

These intervals quantify Monte Carlo uncertainty for the stated family
under the simulation model. They do not adjust for choosing the research
question after seeing the data or for other policy designs explored in
earlier work.

## Results

Maximum regret in percentage points with simultaneous 95% bounds, rounded
to three decimals. Each night policy has a separate decision benchmark.

| Civilian rule | Position | Uniform |
|---|---:|---:|
| N, baseline | 2.844 [2.102, 3.576] | 1.550 [0.839, 2.256] |
| B, ballot | 2.454 [1.744, 3.154] | 1.563 [0.970, 2.148] |
| P, nomination | 2.417 [1.712, 3.113] | 1.550 [0.959, 2.134] |
| M, matching | 0.000 [0.000, 0.101] | 0.012 [0.000, 0.512] |

M's upper bound falls below all three competing lower bounds in both
blocks. In Position it ties for the highest observed win count under
each script. In Uniform it falls one net win short of N under Combined.
Switching from N to M there changes 33 wins to losses and 32 losses to
wins. Under Ballot alone, switching from B to M changes 132 losses to
wins and four wins to losses in Uniform. Matching can have low regret
even when its remaining gain under joint imitation is uncertain.

[Paired counts and intervals](results/regret_v58.json) · [Regret plot](results/regret_v58.pdf) · [Reproduction instructions](REPRODUCE.md#exploratory-fixed-rule-regret)
