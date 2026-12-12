# Natural return under three Night 2 priorities

This experiment asks whether two ordinary Day 1 claimants can naturally reach
the Day 2 civilian voting decision studied in v51, and how much the two receiver
rules gain in that event and across all openings. The board, Night 1, the Day 1
imitation toggle, the returning claimant scripts, and the remaining play are
inherited. Night 2 kills take effect as chosen. The experiment does not alter the
timing or visibility of Day 1 nominations or ballots.

## Arms and observations

Replay all seeds for each combination of three Night 2 modes, two Day 1 mafia
policies, and three Day 2 civilian receivers. Use the inherited decision-keyed
randomness, with a dedicated Night 2 tie stream for the new target choices.

- **Default** uses the inherited choice prioritizing living public claimants
  outside the mafia team.
- **Position** applies the existing `safe_late` seat score to all living
  nonteammates. It favors starting the next day's speech order with a
  nonteammate, then places as many mafia teammates as possible in the final
  four positions. Later score components break geometric ties. Exact ties
  are drawn uniformly from the sorted tied seats.
- **Influence** first scores a living nonteammate's current formal Day 1 call
  by how many other still-living nonteammates cast their first ballot for its
  target. Players without a call receive zero. Its tiebreak uses the same
  position ordering and random stream. Alignment is an observable proxy for
  coordination. It does not establish who caused a ballot.
- **Original** leaves the explicit mafia imitation script off. **Imitation**
  adds the feasible Day 1 counter-nomination and countervote script.
- **N** retains the ordinary recipient rule. **B** uses a legal Day 1 first
  countervote. **M** additionally requires a matching public nomination.
  The two cues distinguish a source only when exactly one side has a witness
  under that rule. Otherwise the receiver falls back to N.

The kill selectors receive the mafia observation and may consider all living
nonteammates, including either claimant where legal. They cannot access the
referee's roles, private checks, or future speech or ballots. After selection,
the existing Day 2 follow-up is activated only if the two source seats
survive. This follow-up prescribes that both sources report when they speak;
receipt under the prescribed follow-up is distinct from a free choice to
report. Role labels used in audit output are attached after simulation.

The all-opening smoke check uncovered a template mismatch in the inherited
last-words copier. When it attaches a target and a verdict to a bare
succession claim, encode it using the legal report template. This applies in
all arms and preserves the copier's selected target, verdict and timing.

## Outcomes and comparisons

The primary denominator is the full 8,192-seed holdout, [248000000, 248008192).
The separate smoke span is [249000000, 249000096). There is no eligibility
screen for all-opening win rates. Record exactly one pair of distinct
ordinary Day 1 inspection statements made by two still-living speakers after
Day 1 resolution, natural survival, actual dual Day 2 reports, civilian
eligibility, a rule identifying one side, and actual Day 2 first ballots.
Count a changed opening and the affected civilian ballots versus N at the
same seed, including any downstream changes within the sequential first
ballot. Report denominators for counts and rates.

For each Night 2 mode, report paired terminal differences B−N, M−N and M−B
under each opponent. Subtract imitation's paired gain from the original
opponent's gain to get attenuation. Nomination protection is attenuation for
B minus attenuation for M. Conditional receiver comparisons use that
opponent's own surviving seeds. Conditional attenuation uses only seeds on
which both opponents keep the same two seats. Unknown effects in empty
eligible samples are left undefined. Outside the receiver's decision gate
all three arms follow the same path.

For terminal differences, use the v51 exact paired multinomial-tail bounds
with family-wise 95% coverage across the three kill modes, the full and
conditional families, their six within-opponent contrasts and three
interactions. Proportion intervals for eligibility are marginal exact 95%.
Frozen cases illustrate the mechanics. Results apply to these scripted
policies and do not identify a timing effect or an equilibrium.

## Reproduction

Run from the repository root in the archived Python and SciPy environment.

```sh
PYTHONPATH=. python scripts/run_natural_countervotes_v54.py --freeze-only
PYTHONPATH=. python scripts/run_natural_countervotes_v54.py --workers 6
PYTHONPATH=. python scripts/run_natural_countervotes_v54.py --verify
```

Use `--output /path/to/new/archive` for an independent reproduction. The
default completed archive cannot be overwritten. Verification checks frozen
inputs, seed coverage, archived row-derived summaries, and deterministic
replays of all saved example trajectories.
