# Selective randomization under conflicting public evidence

The [v59 vote audit](results/v59_votes.json) suggested a prospective test.
Can civilians preserve the benefit of independent randomization without
overriding an existing choice outside the two recommendations?

## Intervention

Keep the [v59 game, timing, eligibility checks and opponent scripts](protocol_v59.md).
Cross Position and Uniform with Ballot and Combined, and run three receivers
per opening. All retain M when zero or one claimant faces a matching
challenge. For two challenges on an eligible civilian's ordinary Day 2 ballot:

- M0 uses the inherited baseline N.
- M1 chooses between the two calls independently with equal probability.
- M2 evaluates N at this voter's live turn, including the previous votes
  publicly cast on this trajectory. If N chooses either admissible call,
  use the same seat-specific fair draw as M1. Otherwise keep the original
  target or abstention. Never use another arm's vote to choose the branch.

Private evidence, corroborated hits, legal targets, runoffs and later play
retain the inherited priorities. Compare histories through the start of Day 2
voting. Store the M2 voters' live N choices, draws, actual ballots and visible
prefixes. M1 and M2 reuse M0 only when there is no first intervention opportunity.

## Planning and stopping

Use 16,384 complete paired openings from 258000000 through 258016383,
including all games without a comparison. Smoke seeds 259000000–259000127
are excluded. Freeze before opening the holdout, then run once to the fixed
size regardless of results. Both night policies share these seeds. There are
196,608 logical outcomes. The unit of inference is the opening.

The [planning calculation](power_v60.py) treats v59 within-call reversals
as a proxy for M2 minus M0 and reverses outside-call changes for M2 minus M1.
These opening-level proxies can fail if live decisions change. For each
scenario, average exact conditional rejection probabilities over the
binomial number of discordant openings, truncating at upper tail 1e-13.
The first candidate size reaching 80% marginal power in all four scenarios
is 16,384. For M2 minus M1 the projected powers are 0.811 and 0.915.
These are plug-in scenarios based on small counts. The [planning output](results/power_v60.json)
does not estimate the probability of simultaneous success.

## Estimands and decision rule

The four primary estimates are M2 minus M0 and M2 minus M1 under Combined,
separately for each night policy. A gain requires a positive simultaneous
lower bound. Claim a replicated advantage over a comparator only if both
night policies pass for that comparator. A general claim over both
comparators requires all four. No equality of night-policy effects is assumed.

For a paired binary outcome, write d for the probability of discordance
and p for the conditional probability that M2 wins given discordance.
The win-rate difference is d times (2p - 1). Use Clopper-Pearson intervals
for the number of discordances in all openings and for gains among
discordances. Set the latter interval to [0,1] with zero discordances.
Each comparison gets 0.05/4 error, allocating 80% to p (the direction
test) and 20% to d (the scale). Thus the two-sided intervals use tail
errors 0.005 and 0.00125 respectively. Project the rectangle by taking
the minimum and maximum product over its four corners. Bonferroni gives
at least 95% joint coverage under independent openings without assuming
independence across arms. This construction targets sparse paired changes.

In a separate secondary 95% family, report M2 gains under Ballot and
the paired reduction in the Ballot-to-Combined loss for each comparator
and night policy. Subtract the Ballot gain from the Combined gain within
each seed. Use the v59 signed-tail bounds across 24 probabilities
(four simple and four interaction contrasts), tail error 0.05/48.
Only interpret positive reductions alongside the absolute Combined effects.

Count actual splits among eligible voters, votes outside the two calls,
changed votes, runoffs, Day 2 exits and terminal reversals. These are
descriptive. Save the first Combined gain and loss against each comparator
for each night policy when present, plus an unaffected control per night.
An unrestricted choice between calls and an independent random decision
can affect coordination jointly. These comparisons cover fixed scripts.

## Reproduction

From the repository root, use Python 3.12.3 and SciPy 1.16.3.
Use a fresh directory for the final two commands.

~~~sh
python workshop/countervotes/power_v60.py
PYTHONPATH=. python scripts/run_selective_v60.py --verify
PYTHONPATH=. python scripts/run_selective_v60.py --freeze-only --output /tmp/selective-v60
PYTHONPATH=. python scripts/run_selective_v60.py --workers 6 --output /tmp/selective-v60
~~~

[Summary](results/v60/summary.json) · [Paired outcomes](results/v60/openings.json.gz) · [Cases](results/v60/cases.json.gz) · [Frozen configuration](results/v60/freeze.json)
