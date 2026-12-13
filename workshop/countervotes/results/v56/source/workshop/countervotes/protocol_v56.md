# Nomination-only civilian evidence

This experiment adds the missing civilian receiver to the v55 factorial and
repeats the original ballot-protection contrast on a new batch. Keep the
4-police, 4-mafia, 8-civilian board, the four Day 1 mafia policies, and the
Position Night 2 policy. The chosen victim stands. The inherited follow-up
scripts generate reports when the two original claimants survive. The
nomination deadline and voting order stay fixed.

| Civilian receiver | Evidence used to mark a claimant as challenged |
|---|---|
| N | Baseline decision |
| B | Timely completed first counterballot |
| P | Timely public counter-nomination |
| M | Both actions from the same player against the same claimant |

For P, the claimant must make an ordinary Day 1 guilty report about a
player outside the claimant pair before that player's ordinary turn. The
accused must then use a public Day 1 ordinary nomination for the claimant.
The cue reads the sequence of messages and needs no ballot from the accused.
The inherited legal-target, private-evidence, common-hit, and Day 2 comparison
checks apply in all arms. If exactly one claimant draws a challenge under the
selected cue, the civilian follows the other claimant's current legal call.
With zero or two challenged claimants, the receiver uses N. The baseline still
receives the same public voting history as in v55.

The mafia's four policies are Original, Nomination only, Ballot only, and
Combined. An action with forcing off can occur under the inherited policy.
All 16 arms are evaluated on the same 8,192 held-out openings. Within an
opponent, the four receivers share the entire history through the start of
Day 2 voting. Later voters can react to earlier public ballots.

## Prespecified analysis and stopping rule

Use the inclusive span 252000000–252008191 for the final evaluation. Smoke
checks use 253000000–253000095. Freeze the config, code, tests, estimands
and stopping rule before opening the final batch. Process the fixed span
once, with all seeds retained, and stop after 8,192 openings. Treat a
software failure as a failed run, document the failure and disposition, and
report the prespecified outcomes regardless of direction or precision.

Let M−R denote the paired difference in the binary town win indicator for
receivers M and R under one opponent. The two primary estimands in percentage
points are

- Delta B = (M−B) under Ballot only minus (M−B) under Combined.
- Delta P = (M−P) under Nomination only minus (M−P) under Original.

A positive Delta B repeats the v55 post hoc contrast. A positive Delta P
means M's advantage over P increases when the mafia forces only nomination.
For each direction, require the lower simultaneous confidence limit to exceed
zero. The two-sided 95% family uses the paired signed-tail construction with
four tail probabilities per interaction and two-sided Clopper–Pearson
intervals at Bonferroni error 0.05/8 each. Each opening contributes once.
Record the full interval, including when it crosses zero.

In a separate secondary 95% family, report each cue's gain over N and M's
advantage over P, using two tail probabilities per effect across 16 effects.
For M−P, flag practical equivalence when the entire simultaneous interval
lies strictly within ±0.5 percentage points. This margin is one win per
200 openings. A confidence interval spanning zero does not establish
equivalence. Report winner counts, the number of altered civilian ballots,
coverage and challenge shapes, the Day 2 eliminated role, and natural
survivor gains as descriptive checks. Primary denominators include every
opening. Conditional summaries use each opponent's surviving returns.

## Reproduction

Run from the repository root using the archived Python and SciPy versions.

~~~sh
PYTHONPATH=. python scripts/run_nomination_receiver_v56.py --freeze-only
PYTHONPATH=. python scripts/run_nomination_receiver_v56.py --workers 6
PYTHONPATH=. python scripts/run_nomination_receiver_v56.py --verify
~~~

Pass an unused output path to reproduce without overwriting the reference
archive. The verifier checks frozen assets, seed coverage, row-derived
statistics, and the selected case trajectories.
