# V61 · Correlated actions and public death records

This is a development pilot with a new set of openings. No model selection, cost comparison, final 448 holdout, or equilibrium claim. See [configuration](../configs/coordination_v61.json). Reproduce from this revision with Python 3.12 and `python3 -m scripts.run_coordination_v61 /tmp/v61-replay` in a fresh directory. Compare against `results/v61`. The freeze records the code and parameter digests before sampling. Git at the reporting revision preserves those exact files. Each JSONL row stores one paired opening, zero-based seats, roles (p/m/c), first kill and inspection, all eight outcomes, first mafia ballots and second-night proposals.

## What changes

All games use sequential public votes and one runoff for tied leaders. Last words go to the first three deaths, unless already terminal. Hidden never releases a role. Open exposes night and vote victims to both sides after last words, before the next decision, even if the speech allowance has run out. Terminal deaths have no subsequent decision. All policies see only personal observations. No private check is published automatically.

Reuse the simple hit_trust and fake_hunt speech scripts from policies.py, not the extended workshop receivers. Random investigation excludes teammates and previous checks when possible. A police spokesperson or eligible dead officer reports a real hit if available. Civilians claim civilian. One mafia spokesperson or eligible dead mafia invents a hit, preferring a non-mafia claimant. Officers use private hits and exclude known good seats. Civilians add two points per distinct latest accusing source for a legal target and break ties uniformly. No credibility updates or binding nominations. With disclosure civilians discard exposed mafia reports and first follow the latest legal hit from a revealed officer, assuming truthful officers. The actual single mafia kill is uniform over living non-mafia, preferring claimants, then within that pool voters against a now exposed mafia on the most recent first ballot. There is no self-kill in these scripts. Reveals plus these uses form one intervention.

The mafia voting pool consists of living non-mafia claimants if possible, otherwise living non-mafia, intersecting with legal candidates before prioritizing. Abstain on empty. Ignore vote prefixes. Apply the same convention to all days and runoffs.

* independent draws uniformly for each voter.
* shared uses the lowest living mafia seat's uniform draw for everyone, a hypothetical private correlation device. Conditional on a common history each voter has the same marginal distribution as under independent.
* anchor selects the first eligible seat in public speech order.
* ego selects the first eligible seat clockwise from the individual voter. These last two change target preferences.

The second-night probe asks all living mafia independently, using common mafia knowledge and the kill preference above. It compares fresh independent draws, anchor and ego. Proposals never alter the one executed kill. Include only at least two mafia and two options for disagreement. Average the fraction of unequal unordered pairs within each opening, then across openings. Independent prediction is 1 − 1/K for K tied targets. Never compare selected populations as causal effects.

## Evaluation

First rerun the separate 18 by 8 tiny simultaneous benchmark. V61 itself enumerates 12 unlabeled 112 deals times nine first nights and all 420 unlabeled 224 deals. Later randomness is sampled once per opening, including first-night actions in 224. Independently sample 336 and 448. Preserve the same deal and decision keys across all eight arms. Primary descriptive comparisons use every opening, including early terminations. Report town wins for shared minus independent within each disclosure regime, and the open minus hidden difference of these paired differences. Also show disclosure within each random convention. Use unadjusted normal 95% intervals from opening differences on sampled boards only. These are exploratory, with no multiplicity or rare-event guarantee. The deterministic variants and first-ballot splits are diagnostics. On 112 only civilian deaths can precede further decisions and there is no teammate pair. Expect no change from disclosure or shared draws versus independent there.
