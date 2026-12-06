# v51 Countervote Evidence Protocol

## Question

Does requiring a public counter-nomination add useful information when the accused player's first-round ballot is already observable? Does the answer change when the mafia can imitate the sequence?

The experiment keeps the [448 rules, opening policies, and conditional Day 2 setup](README.md) from v50. It preserves the three-way screen across the original, always-countervote, and lead-protection opponents. A seed qualifies only if all three leave the same two distinct Day 1 report sources alive after the first day. Night 2 retains both original claimants so they can renew their reports. The lead-protection policy is used for screening only.

## Six experimental arms

| Day 2 civilian policy | Action in an eligible decision |
|---|---|
| Neutral | Use the frozen v50 fallback without prioritizing a Day 1 countervote. |
| Ballot only | Count a Day 1 target's completed first ballot for the claimant who accused them, provided the ordinary guilty report was visible before the target's ordinary turn. |
| Nomination and ballot | Use the frozen v50 cue. The accused player must nominate the claimant after the report in an ordinary turn and then cast that same first-round ballot. |

Each receiver is evaluated against the original Day 1 mafia policy and the always-countervote policy. The latter allows a non-spokesperson mafia member, when accused before their ordinary turn, to nominate the accuser and actually vote for them in the ordinary first round. All arms use the same prepared Day 2 mafia reporting policy. An active civilian receiver favors the other source's existing legal recommendation when exactly one source was challenged by its qualifying cue. If both or neither were challenged, the receiver uses the neutral fallback. Private knowledge, a corroborated guilty report, protection based on clear reports, and candidate restrictions retain their inherited priority. The treatment changes civilian Day 2 first-ballot decisions only.

## Sampling and interpretation

Screen 8,192 consecutive formal seeds beginning at 244000000. Use the separate 96-seed block beginning at 245000000 for smoke checks. Within an opponent, all three receivers share the same public history through the start of Day 2 voting. Later votes can change in response to previously cast public ballots. Across opponents, keep the matched seed and claimant pair. Day 1 public actions can differ. Score the role of the followed claimant and of the eliminated player after the game.

Use the matched seed as the unit for final town win differences. Compare ballot only and nomination plus ballot to neutral within each opponent and compare nomination plus ballot to ballot only. Also estimate the change in each of the three differences when switching opponents, defined as the contrast against the original opponent minus the same contrast against the always-countervote opponent. Compute the six effects and three interactions within seed. Their 95% simultaneous intervals use Clopper–Pearson bounds on 24 signed tail probabilities and a Bonferroni correction. Use a predeclared margin of **one percentage point** to judge practical replacement. A simultaneous interval wholly within ±1 point supports practical equivalence in this experiment. An upper bound below +1 point for the bundled-minus-ballot-only difference rules out a loss of at least one point from replacing the bundled rule. Wider intervals leave the relevant decision open.

Record screening and legal opportunity, actual vote changes, zero/one/two challenged claimants, recommendations followed, Day 2 elimination, and final winner. Repeated votes within a game describe the mechanism. Replay the first, middle, and last eligible seeds. Within each opponent, archive the first eligible seed in each case category: the bundled rule gains a win, loses a win, or changes the Day 2 elimination while keeping the winner. Read any result as conditional on the Night 2 intervention, the frozen opponents, and the fixed receiver gate. The experiment does not estimate how often the scenario arises with natural night kills.

## Prior evidence

- [v48 baseline ablation](../../docs/novelty_ablation_results_v48.md) motivates removing the bonus for a newly reported seat.
- [v49 evaluation and case 240000001](../../docs/adaptive_counter_results_v49.md) provide a separately seeded example of imitation changing which claimants are challenged.
- [v50 main report](../../docs/response_cost_results_v50.md), [run manifest](../../results/v50/manifest.json), and [paired observations](../../results/v50/pairs.json.gz) establish the historical comparison for the bundled cue.
