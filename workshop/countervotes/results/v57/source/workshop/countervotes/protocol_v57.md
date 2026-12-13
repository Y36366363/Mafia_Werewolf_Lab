# Countervote robustness under a uniform Night 2 kill

Run the [v56 factorial](protocol_v56.md) with a different Night 2 policy.
The first night, the four Day 1 mafia policies, the four civilian
receivers, the scripted reporting of surviving claimants, and later nights
use the same rules as v56. On Night 2, choose uniformly from the sorted
set of all living nonteammates observed by the mafia. Each seat in that set
has probability one divided by its size. No claimant receives protection.
The drawn victim takes effect even if killing that player removes the
Day 2 comparison. There is no seat score, influence score, or role lookup.

Use the independent holdout span 254000000–254008191 and smoke span
255000000–255000095, both inclusive. Each of the 8,192 holdout seeds
provides sixteen paired outcomes. Stop at the fixed sample size. Freeze
the estimands, procedure, and inputs before the holdout run. Repeat any
failed implementation trial without changing the design or screening
seeds, and document the failure before reporting results.

## Estimates and mechanism checks

Use the v56 primary two-contrast family, Delta B and Delta P, with the
same positive directions and simultaneous 95% signed-tail bounds.
These are effects under Uniform. Comparing their sizes with v56 is
descriptive, since the two batches use separate seeds. Under each opponent
report B, P, and M minus N and the M-minus-P comparison with the same
secondary coverage and practical margin as in v56.

For each evidence rule, G is its paired win-rate gain relative to N.
Report two additional contrasts. Total joint-imitation attenuation is
G(Original) minus G(Combined). The joint attenuation beyond the sum of
the two isolated attenuations is G(Nomination) plus G(Ballot) minus
G(Original) minus G(Combined). Construct a separate 95% simultaneous
family covering these six contrasts for B, P, and M. The theoretical
absolute bounds are 2 and 4 respectively, giving 36 signed tail
probabilities for the Bonferroni allocation.

Tabulate the fraction of all openings with a dual report and the fraction
where at least one civilian can use the rule. Also give the dual-report
fraction among eligible Day 1 pairs and the number of common returns with
the same claimants across opponents. Conditional terminal estimates use
each opponent's own returning openings, with a separate descriptive paired
estimate of the two primary effects on the shared returning subset.
An empty conditioning set leaves the corresponding estimate undefined.

For the two evidence-loss pathways, read public claims on N's trajectory.
First count eligible civilian decisions with challenges to both claimants,
which makes the cue fall back to N. Then count decisions with exactly one
challenge and how often the unchallenged source is the true officer. Join
the source's identity only for offline evaluation. Counts of civilian
decisions are descriptive and can repeat within an opening. Record actual
Day 2 ballot changes and the resulting eliminated role as additional
process checks.

## Reproduction

From the repository root with the archived Python and SciPy versions:

~~~sh
PYTHONPATH=. python scripts/run_uniform_countervotes_v57.py --freeze-only
PYTHONPATH=. python scripts/run_uniform_countervotes_v57.py --workers 6
PYTHONPATH=. python scripts/run_uniform_countervotes_v57.py --verify
~~~

Use a new output path for a separate run. The verifier checks archived
hashes, the full seed span, the realized uniform draws and their legal
pools, summary calculations, and selected full trajectory replays.
