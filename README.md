# Mafia / Werewolf Lab

**arXiv preprint** · [Strategic Imitation of Public Votes in a Hidden-Role Game](https://arxiv.org/abs/2612.20800) · [PDF](https://arxiv.org/pdf/2612.20800)

[Replication guide](workshop/countervotes/REPRODUCE.md) · [Figures and tables](workshop/countervotes/figures_and_tables.pdf) · [中文文档与实验记录](README.zh.md)

## Research question

Can requiring an accused player’s public nomination and actual ballot to agree preserve the value of a countervote when the opposing team can imitate it?

The simulator models a 16-player hidden-role game with **4 police officers, 4 mafia members, and 8 civilians**. Police know their teammates and share one private investigation per night. Mafia know their own teammates. Roles stay hidden at death. The mafia win when the last officer is eliminated, even if civilians remain. The town wins when the last mafia member is eliminated. This asymmetry helps explain why a numerical majority can still have a low baseline win rate.

## Agents and evaluation

Agents use hand-written policies with controlled randomization and act on their role’s private observations and the public history. Speeches are structured messages, and ballots become public as they are cast. Each holdout evaluates frozen strategies on matched role deals and decision-keyed random streams. The archives include per-opening outcomes and replay examples.

## Main result

A **countervote** is a ballot cast by an accused player against their accuser. On Day 2, when two returning police claimants recommend different targets and the baseline leaves the choice unresolved, the matching rule looks for a player who heard the accusation, nominated the accuser during their turn, and voted for the accuser on the first ballot. If the Day 1 record challenges exactly one claimant, the civilian follows the other claimant’s recommendation.

The table reports the matching rule’s gain in **final town win rate** over the baseline under the same opponent, in percentage points. The imitation scripts force the indicated actions when legally available. Each row uses all **8,192 held-out openings** from an independent batch. The second-night kill stands even when it removes a claimant.

| Night 2 policy | Original opponent | Imitates nomination only | Imitates ballot only | Imitates both |
| --- | ---: | ---: | ---: | ---: |
| [Position-based kill](workshop/countervotes/results/v56/summary.json) | +2.83 | +2.81 | +2.84 | +0.39 |
| [Uniform kill among living non-mafia](workshop/countervotes/results/v57/summary.json) | +1.54 | +1.54 | +1.55 | −0.01 |

Matching retained a gain when the opponent imitated one action. Both prespecified comparisons against the corresponding single-action rule had simultaneous 95% intervals above zero in each holdout. When the opponent imitated both actions, the gain shrank and both intervals for the remaining gain included zero. [Contrast definitions and paired checks](workshop/countervotes/REPRODUCE.md#confirmatory-contrasts-and-the-two-new-holdouts)

## Limitations

- The results apply to these scripted opponents, the public speaking and voting order, and the rules for follow-up reports. The rule needs both claimants to survive and report again. Opportunities to use it depend on the night-kill policy.
- The 16-player results are fixed-policy estimates. Exact certificates elsewhere in the repository apply to finite restricted strategy matrices. Full-game equilibrium, human play, and Werewolf-specific roles are outside the scope of this study.
