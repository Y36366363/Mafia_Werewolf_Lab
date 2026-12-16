# Independent civilian votes after two matching challenges

The earlier transition audit grouped openings by observed challenges. This
experiment intervenes on the choice made after both claimants face matching
challenges. It uses the [Position](protocol_v56.md) and [Uniform](protocol_v57.md)
scripts without a kill redirect. Both arms retain the 16-player environment,
police reply setting, nomination timing, public first ballots, follow-up reports,
and later play. Each opening has the same deal and keyed decision streams across
both night policies, both mafia scripts and both civilian rules.

## Only the double-challenge fallback changes

Ballot forces the eligible mafia counterballot, leaving the nomination to
ordinary play. Combined forces both actions. M0 is the original matching
rule. M1 changes only an eligible civilian's Day 2 ordinary first ballot
when each claimant has a valid Day 1 challenge (accusation, timely nomination,
matching first ballot by the accused). The inherited gate requires two
returning claimants with different feasible calls, and preserves private
evidence, corroborated hits, target protection and all higher priorities.

M0 uses the inherited baseline on two challenges. M1 draws independently
for each eligible civilian between the two legal calls with probability
one half each. Sort by claimant seat and index the calls with a fair binary
draw keyed by opening, day, phase v59_individual_fallback and voter seat.
This extra stream leaves all other draws intact. The same seat uses the
same draw across paired arms where eligible. There is no shared public draw.
A single challenge still favors the other source. No challenges still use
the ordinary baseline. Runoffs retain the existing rules. Later voters
observe earlier actual votes and can respond as usual.

## Frozen evaluation

Use all 8,192 openings from 256000000 through 256008191 inclusive. The
128 smoke openings start at 257000000 and are excluded. Stop after this
fixed span, regardless of direction, event counts or interval widths.
Only reuse a continuation when no intervention can arise before divergence.
A recorded double challenge can occur naturally under Ballot.

For each night policy let g(a) be the paired mean of M1 minus M0 town wins
under script a. Estimate both primary contrasts on all openings.

- g(Combined) measures improvement against joint imitation.
- D = g(Combined) - g(Ballot) measures reduction in the win-rate drop
  from Ballot to Combined. D can be positive when only Ballot gets worse.

Report g(Ballot) alongside these. For a given night policy claim improved
defense against joint imitation only if the simultaneous lower limits for
both primary contrasts exceed zero. Examine each night policy separately.
A crossing interval leaves the sign unresolved. Use one two-sided 95%
family across all six estimates, with 16 signed tail probabilities
(two per simple contrast, four per interaction, twice for the night policies).
For each tail use Clopper-Pearson limits at one-sided error 0.05/32
and combine them by signed addition. The unit is the entire paired opening.

## Process measures and checks

Count openings with eligible double challenges, voters, changed civilian
ballots, and Day 2 elimination and terminal reversals. In the affected
openings count a split when at least one affected civilian votes for each
of the two calls. Report the counts for each arm, the number with at least
two eligible voters and any changes in eligibility. Also tabulate split
support among all live civilians for the two calls and runoff frequency.
Votes outside those two calls (including abstentions) count toward neither
side. These measures describe possible coordination costs. They do not
identify a causal effect of splitting votes on victory.

Check the common pre-ballot history and record per-seat choices, the two
calls, private-draw assignments, actual votes and terminal outcomes.
Replay the first Combined split with a gain and the first with a loss
per night policy when present. Include the first affected Ballot opening
and a control without a double challenge for each policy. Check the
control by running both paths explicitly. Preserve input hashes and all
paired rows. Use an independent output directory for reproduction.
