# Factorial ablation of counter-nomination and countervote

Does a mafia player need to alter the first ballot, the public nomination, or
both to erode the value of the civilian countervote receivers? Cross the two
forced actions with the three unchanged receivers under the 448 game, v54's
public position-based second-night kill, and unscreened openings. The chosen
victim stands. When both original claimants survive, use the existing scripted
renewal. First-night rules, information access, and the rest of play follow v54.

| Day 1 opponent | Replace legal nomination | Force first ballot |
|---|---|---|
| Original | No | No |
| Nomination | Yes | No |
| Ballot | No | Yes |
| Combined | Yes | Yes |

The existing response slot admits a non-spokesperson mafia member after an
ordinary guilty report against their own seat by a living nonteammate. Store
the last such accuser visible at that player's ordinary speech extension.
Use that same target for either forced action. Do not treat a later accusation
as grounds for an earlier nomination. Do not use a nomination as a prerequisite
for forced voting. With either action off, retain the inherited decision on
that branch's actual history, including naturally matching actions. All votes
are legal first-round votes and retain their existing publication timing.
The original and combined arms are checked against matched v54 replays.

N is the ordinary Day 2 receiver, B reads a legal first-round countervote, and
M also requires a matching prior nomination. The three receivers use identical
public histories until the first Day 2 ballot within each opponent. Across
opponents, changing a nomination can affect other players' decisions before
voting. The factorial estimates these total policy effects.

## Outcomes and comparison

Freeze 8,192 holdout seeds in [250000000, 250008192) and a separate 96-seed
smoke span [251000000, 251000096). Each holdout seed supplies all twelve
planned outcomes. Primary estimates use every seed. Record legal response
opportunities, matching nominations, actual countermoves and ballot overrides,
natural survival and dual renewal, receiver eligibility, civilian ballot
changes, votes following the true claimant, Day 2 elimination roles, and
terminal wins.

For each opponent and receiver B or M, estimate the paired terminal gain
relative to N. For each receiver report the effect of enabling either action
at both settings of the other action. Positive differences denote attenuation
of its gain, and the factorial interaction is joint attenuation minus the
sum of the two isolated attenuations. A simultaneous interval wholly within
±0.5 percentage points for enabling nomination with forced voting supports
practically similar attenuation for ballot-only and combined imitation, on
the all-opening scale. This margin corresponds to one net win per 200
openings. Report N win levels as well, since minimizing a receiver's gain
and maximizing mafia wins are distinct objectives.

Use Clopper–Pearson bounds and Bonferroni correction over the signed tail
probabilities of the eight primary gains, eight simple effects, and two
factorial interactions for joint 95% intervals. Use seed-level paired
differences throughout. As descriptive breakdowns, report each opponent's
own surviving cohort and the shared cohort in which all four opponents keep
the same claimant pair. Survival can be affected by the experimental actions.
Illustrative archived cases are selected by fixed ballot and exile criteria.

## Reproduction

Run from the repository root with the Python and SciPy versions in the freeze.

```sh
PYTHONPATH=. python scripts/run_countervote_factorial_v55.py --freeze-only
PYTHONPATH=. python scripts/run_countervote_factorial_v55.py --workers 6
PYTHONPATH=. python scripts/run_countervote_factorial_v55.py --verify
```

For an independent run, pass an unused `--output` path. The archive verifier
checks the exact seed span, hashes, row-derived summaries and saved replays.
