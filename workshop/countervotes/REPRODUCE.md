# Strategic Imitation of Public Votes in a Hidden-Role Game

From the repository root, run
`python workshop/countervotes/build_replication.py replication.zip`
to create a portable public copy with the original license. Use a new
filename. Extract it, enter the replication directory, and follow the
[installation and replay guide](replication/README.md).
The [six-table result map](replication/RESULTS.md) indexes the current
analysis. Earlier table numbers below refer to the original study reports.

This guide indexes the simulator, frozen protocols, and data for the 16-player countervote study. The [game rules and information model](README.md) describe the 4-police, 4-mafia, 8-civilian setting and its scripted agents. The study asks when an accused player's first ballot against an accuser remains useful once the mafia can imitate the same public response.

A Day 2 civilian uses **N** as the baseline, **B** to read a qualifying Day 1 countervote, **P** to read a timely nomination alone, or **M** to require both actions from the same player. The evidence rules act on the ordinary first ballot when two returning claimants have distinct admissible recommendations and exactly one has a qualifying challenge. The payoff is the town's final win indicator. The unit of paired inference is the opening seed.

## Experiments and data

| Comparison | Opening seeds | Protocol | Summary and per-opening data |
|---|---|---|---|
| Protected claimant returns (v51) | 244000000–244008191, with 2,712 matched openings retained | [Protocol and design](protocol_v51.md) | [Summary](results/v51/summary.json), [screen](results/v51/screen.json.gz), [paired outcomes](results/v51/pairs.json.gz) |
| Default night-kill coverage (v52) | 246000000–246008191, with 2,720 matched openings retained | [Coverage audit](protocol_v52.md) | [Summary](results/v52/summary.json), [screen](results/v52/screen.json.gz) |
| Daily eliminations and final survivors (v53) | The same 2,712 protected openings as v51 | [Replay protocol](protocol_v53.md) | [Summary](results/v53/summary.json), [paths](results/v53/paths.json.gz) |
| Unredirected Night 2 priorities (v54) | 248000000–248008191, all openings | [Night-policy comparison](protocol_v54.md) | [Summary](results/v54/summary.json), [paired outcomes](results/v54/openings.json.gz), [case replays](results/v54/cases.json.gz) |
| Separate nomination and ballot responses (v55) | 250000000–250008191, all openings | [Factorial design](protocol_v55.md) | [Summary](results/v55/summary.json), [paired outcomes](results/v55/openings.json.gz), [case replays](results/v55/cases.json.gz) |
| Nomination-only civilian receiver (v56) | 252000000–252008191, all openings | [Receiver factorial](protocol_v56.md) | [Summary](results/v56/summary.json), [paired outcomes](results/v56/openings.json.gz), [case replays](results/v56/cases.json.gz) |
| Uniform Night 2 kills (v57) | 254000000–254008191, all openings | [Night-policy robustness](protocol_v57.md) | [Summary](results/v57/summary.json), [paired outcomes](results/v57/openings.json.gz), [case replays](results/v57/cases.json.gz) |
| Exploratory maximum regret (v58) | Reuses v56 and v57 separately | [Decision and benchmark](protocol_v58.md) | [Paired comparisons](results/regret_v58.json), [interval plot](results/regret_v58.pdf) |
| Independent fallback under two challenges (v59) | 256000000–256008191, shared across both night policies | [Fallback intervention](protocol_v59.md) | [Summary](results/v59/summary.json), [paired outcomes](results/v59/openings.json.gz), [case replays](results/v59/cases.json.gz), [vote audit](results/v59_votes.json) |
| Selective fallback under two challenges (v60) | 258000000–258016383, shared across both night policies | [Selective intervention](protocol_v60.md) | [Summary](results/v60/summary.json), [paired outcomes](results/v60/openings.json.gz), [case replays](results/v60/cases.json.gz), [decision audit](results/v60_decisions.json) |

Seed ranges are inclusive. Each simulation archive contains a manifest, its frozen settings, and a source snapshot. The regret analysis checks its two input archives and creates no new openings. The unredirected experiments let the chosen Night 2 victim stand. Both original sources give scripted reports if they survive. The v55 factorial fixes the Position policy and independently turns on the mafia's nomination and first-ballot responses.

## Check the reference archives

Run from the repository root with Python 3.12.3 and SciPy 1.16.3. From a fresh Python environment, install SciPy with `python -m pip install scipy==1.16.3`.

```sh
PYTHONPATH=. python scripts/verify_countervote_components_v51.py
PYTHONPATH=. python scripts/run_natural_countervotes_v52.py --verify
PYTHONPATH=. python scripts/audit_countervote_paths_v53.py --verify
PYTHONPATH=. python scripts/run_natural_countervotes_v54.py --verify
PYTHONPATH=. python scripts/run_countervote_factorial_v55.py --verify
PYTHONPATH=. python scripts/run_nomination_receiver_v56.py --verify
PYTHONPATH=. python scripts/run_uniform_countervotes_v57.py --verify
PYTHONPATH=. python scripts/run_fallback_v59.py --verify
PYTHONPATH=. python scripts/run_selective_v60.py --verify
```

Verification checks archived outcomes, input hashes, and the comparisons described in the protocols. For a fresh simulation, follow the linked protocol and pass a new output directory. Replaying v53 uses the archived v51 openings.

## Reproduce the additional manuscript calculations

```sh
PYTHONPATH=. python workshop/countervotes/audit_manuscript_results.py --replay-position > /tmp/countervote-manuscript-results.json
diff -u workshop/countervotes/results/manuscript_checks.json /tmp/countervote-manuscript-results.json
```

The [audit script](audit_manuscript_results.py) uses the same frozen seeds. It verifies exactly which openings kept the same two claimants across opponents, counts terminal winner changes, and replays eligible Position paths to recover challenge counts. The [reference output](results/manuscript_checks.json) records each four-stage decomposition row as total openings, returns, eligible openings, openings with at least one changed civilian ballot, and net additional town wins. The Position challenge totals count civilian decisions within games. The factorial output includes the post hoc difference between M's advantage over B under ballot-only imitation and under joint imitation, with its expanded simultaneous interval. The original v55 summary retains the primary factorial intervals.

## Interpreting the results

The protected comparison measures what the response does when both claimants can return. The night-policy comparison includes all openings, including those where the countervote cue never becomes usable. The v56 factorial adds P, a civilian rule that reads the public nomination alone. The v57 factorial repeats both v56 primary contrasts under a uniform legal Night 2 kill, with an independent seed batch and the same reporting scripts. The simulator estimates performance of these policies under the specified speaking and voting rules.

## Figures, tables and paired transitions

The [display PDF](figures_and_tables.pdf) and [standalone LaTeX source](figures_and_tables.tex) contain the five figures and seven tables from the preprint. Compile the source twice with pdfLaTeX. The source contains the plotted values and table entries. The scripts below verify the underlying results.

| Displays | Evidence |
|---|---|
| Figures 1–2 | Public timing and civilian decision rules in the [study description](README.md) |
| Figure 3 and Tables 1–3 | Protected and unredirected gains, coverage, and the four-stage decomposition in the [manuscript checks](results/manuscript_checks.json) and the v51, v52 and v54 archives above |
| Figure 4 and Table 4 | [Factorial gains and simultaneous intervals](results/v55/summary.json) |
| Table 5 | [Paired transition audit](audit_v55_transitions.py) and [expected output](results/v55_transitions.json) |
| Figure 5 and Table 6 | [Position replication](results/v56/summary.json), [Uniform replication](results/v57/summary.json), and [paired checks](results/holdout_checks.json) |
| Table 7 | [Daily outcomes in the protected cohort](results/v53/summary.json) |

Table 5 is an exploratory reanalysis of the same 8,192 factorial openings. Compare Ballot with Combined, keeping the forced ballot on. Classify each opening once by the challenges M recognizes on the N path in each arm. Compare actual Day 2 exile seats and terminal winners under M. The groups use both arms and describe paired outcomes without identifying a mediation effect.

From the repository root, run the following commands. Omit `--replay` for a standard-library-only check of the archived records.

```sh
PYTHONPATH=. python workshop/countervotes/audit_v55_transitions.py --replay > /tmp/v55_transitions.json
diff -u workshop/countervotes/results/v55_transitions.json /tmp/v55_transitions.json
```

The optional replay compares both M transcripts against the archive for every opening with a different winner. It also compares M with N event by event in the arm where neither or both claimants face challenges. Of 193 wins that became losses, 183 changed from a challenge to the false claimant alone to challenges to both. The other ten changed from neither to the genuine claimant alone. No losses became wins.

## Confirmatory contrasts and the two new holdouts

The [holdout audit](audit_holdouts.py) independently rebuilds the two primary contrast histograms and the descriptive changes in winners under M from the per-opening archives. It checks the archived win totals and gain estimates for Figure 5. The two archive verifiers above also recompute the intervals. Run the following commands from the repository root.

~~~sh
python workshop/countervotes/audit_holdouts.py > /tmp/countervote-holdouts.json
diff -u workshop/countervotes/results/holdout_checks.json /tmp/countervote-holdouts.json
~~~

Use all 8,192 seeds separately in each block. Delta B subtracts M minus B under Combined from M minus B under Ballot. Delta P subtracts M minus P under Original from M minus P under Nomination. Each block uses a joint 95% family for these two prespecified contrasts. The 16 secondary intervals per block and six Uniform attenuation intervals have separate coverage. Differences across independent night-policy blocks are descriptive.

| Block | Delta B (pp) | Delta P (pp) | Wins becoming losses under M | Losses becoming wins under M |
|---|---:|---:|---:|---:|
| Position replication | 2.454 [1.823, 3.075] | 2.417 [1.790, 3.035] | 205 | 4 |
| Uniform replication | 1.563 [1.024, 2.094] | 1.550 [1.013, 2.080] | 132 | 4 |

The last two columns refer to the exploratory change from Ballot to Combined. In 191 of the 205 and 114 of the 132 adverse reversals, the false claimant alone was challenged under Ballot and both were challenged under Combined. These two new blocks are separate from Table 5.

## Exploratory fixed-rule regret

The [v58 analysis](protocol_v58.md) uses the two existing factorial archives
to compare four fixed rules against a benchmark that knows the mafia script.
The [audit](audit_regret_v58.py) checks input hashes, seed sequences and all
32 win totals. It reconstructs 48 paired comparisons with one simultaneous
95% family across the two night policies. The [reference JSON](results/regret_v58.json)
gives wins, discordant outcomes, script-specific regret and maximum regret.
Each pair key gives the direction of subtraction. For example, B-M records
town wins unique to B under left_only and wins unique to M under right_only.

Run from the repository root in the reference environment above.

~~~sh
PYTHONPATH=. python workshop/countervotes/audit_regret_v58.py > /tmp/countervote-regret.json
diff -u workshop/countervotes/results/regret_v58.json /tmp/countervote-regret.json
~~~

To regenerate the [interval plot](results/regret_v58.pdf) from the reference
JSON, use Matplotlib 3.9.2 and run
`python workshop/countervotes/plot_regret_v58.py`. The points show empirical
maximum regret. The horizontal bars show the simultaneous bounds.

For the distinction between regret and worst absolute payoff, read
`blocks.uniform.scripts` in the reference JSON. Take the minimum of each
rule's win counts over the four scripts. These minima are 2,367 for N
and 2,366 for B, P and M. By contrast, the largest gap from the best
fixed rule for each script is 127 wins for N and one for M. This is a
descriptive comparison of objectives on the same data. M1 below faced
only two scripts and has no four-script regret estimate.

## Independent votes under conflicting evidence

The [v59 protocol](protocol_v59.md) compares the inherited matching rule
(M0) with an independent fair draw between the two admissible calls (M1)
only when both claimants face matching challenges. Both night policies
use the same 8,192 opening seeds, 256000000 through 256008191. The
[summary](results/v59/summary.json), [paired rows](results/v59/openings.json.gz),
[replays](results/v59/cases.json.gz) and [frozen inputs](results/v59/freeze.json)
cover the Ballot and Combined scripts. Each effect is a proportion in the
JSON. Multiply it by 100 to report percentage points.

Run the [verifier and simulator](../../scripts/run_fallback_v59.py) from
the repository root. The first command checks the archived results. Use
a fresh path for the second and third commands to reproduce the experiment.

~~~sh
PYTHONPATH=. python scripts/run_fallback_v59.py --verify
PYTHONPATH=. python scripts/run_fallback_v59.py --output /tmp/fallback-v59 --freeze-only
PYTHONPATH=. python scripts/run_fallback_v59.py --output /tmp/fallback-v59 --workers 6
~~~

The per-opening data retain actual civilian first ballots and eligible
seats for triggered pairs. Calls are ordered by claimant seat, with
zero-based seat numbers throughout. A split means each call received at
least one vote in the specified group. The additional [vote audit](audit_fallback_votes.py)
groups openings by whether any eligible M0 voter went outside the two
calls or abstained. This is exploratory because M1 changes both the
decision method and, in some openings, the set of targets receiving votes.

~~~sh
python workshop/countervotes/audit_fallback_votes.py > /tmp/fallback-votes.json
diff -u workshop/countervotes/results/v59_votes.json /tmp/fallback-votes.json
~~~

The two primary effects use all 8,192 paired openings per night policy.
The table reports percentage points and simultaneous 95% intervals from
the six-effect family in the protocol. A positive D means that moving
from Ballot to Combined costs the town less under M1 than under M0.

| Night 2 | M1 minus M0 under Combined | Reduction in the Ballot-to-Combined loss (D) |
|---|---:|---:|
| Position | +1.428 [0.745, 2.108] | +1.184 [0.483, 1.882] |
| Uniform | +0.586 [-0.158, 1.329] | +0.439 [-0.210, 1.087] |

Only Position met both improvement criteria. Under Combined, eligible
civilians split between the two calls in 733 of 789 affected Position
openings and 803 of 866 Uniform openings under M1. M0 had no such splits.
In the [exploratory audit](results/v59_votes.json), the net gains under
Combined came from openings where the M0 voters already chose within the
two calls. This comparison leaves the separate effects of randomization
and restricting the choice set unresolved.

To check the illustrative reversal, select `position_gain` in the case
archive (seed 256000006). Add one to the stored seats for display.
Count all targets in the Day 2 `votes` event, including non-civilians.
Officer 13 and mafia member 14 received 8 and 5 votes under M0 and
6 and 7 under M1, respectively. This is one of the 155 gains under
Combined and Position. There were also 38 losses. The case is not an
additional observation.

## Selective votes under conflicting evidence

The [protocol](protocol_v60.md) specifies M2 and the four primary comparisons.
The same 16,384 openings supply twelve outcomes each. The first fallback
experiment informed planning and is excluded from these estimates. To check
the archived inputs, planning scenarios and action records, run from the
repository root with Python 3.12.3 and SciPy 1.16.3.

~~~sh
export PYTHONPATH=.
ref=workshop/countervotes/results
out=$(mktemp -d)
python scripts/run_selective_v60.py --verify
python workshop/countervotes/power_v60.py > "$out/power.json"
diff -u "$ref/power_v60.json" "$out/power.json"
python workshop/countervotes/audit_selective_v60.py > "$out/decisions.json"
diff -u "$ref/v60_decisions.json" "$out/decisions.json"
python workshop/countervotes/audit_evidence.py > "$out/evidence.json"
diff -u "$ref/evidence_checks.json" "$out/evidence.json"
~~~

The [cross-study checks](audit_evidence.py) verify nine file manifests,
seed ranges, protected replay identities and archived signed-tail intervals.
Use the [separate regret audit](audit_regret_v58.py) for the reused holdouts.
The [additional results](results/evidence_checks.json) reconstruct the four
primary rectangles from paired winners. Signed-tail sensitivity intervals
are exploratory. The exact paired p-values are unadjusted and are not the
decision rule. Minor numerical differences in the last digits can depend
on the SciPy build.

For a complete regeneration of the selective experiment in a new directory,
use the following after setting the variables above. Keep the source and
the archived reference files unchanged. Compressed file bytes can depend
on the compression library. Compare decoded JSON if needed.

~~~sh
python scripts/run_selective_v60.py --freeze-only --output "$out/replay"
python scripts/run_selective_v60.py --workers 5 --output "$out/replay"
for name in freeze.json summary.json cases.json.gz openings.json.gz manifest.json
do
  cmp "$ref/v60/$name" "$out/replay/$name"
done
~~~

The main protected table uses v51, the two receiver contrasts and their
gain plot use v56 and v57, and the regret plot uses v58. The selective
table is in blocks / night / effects / comparator / combined in the v60
summary. The supplemental tables use v54, v59 and v60 (ballot and D),
respectively. The individual votes and runoff counts use v60 decisions
and the cross-study checks. In the case archive select Position and
Combined, seed 258000187, and add one to each stored seat. On Day 2 M1
eliminates seat 7 by 7 to 6. M2 retains five votes on seat 4. Seats 4
and 12 tie before the runoff eliminates 12 by 10 to 3. Seed 258002653
illustrates a loss from preserving votes. These cases are already counted.
