# v65 · Timing a police claim under pursuit

The primary question is when a living officer should release a real check if any surviving public officer will be targeted. Keep the rules, hidden deaths, first three last words, mixed cover, gap inspection, safe late opening, strong receivers and combined imitation from v63. The v64 pilot restricted the extra kill to a particular two-option choice. Here pursuit is unconditional whenever at least one known non-ally has publicly claimed or reported and remains alive. Use all 2,048 new 448 openings. 224 and 336 have 1,024 each for transfer. Ranges and decision probabilities are frozen in configs/disclosure_v65.json. Development fixtures use the 290 million block.

## Policies

Compare unchanged legacy speech under pursuit with ten alternatives. All new policies keep truthful last words, do not declare in the runoff, and allow at most one ordinary officer each day. Skip a day if a teammate already reported that day's last words. Release the latest still-live mafia check if available, otherwise the latest inspection. Keep all private reasoning and team votes unless explicitly masked. The civilian receiver does not change with timing.

- first uses the first officer every day. last uses the last officer on Day 1 and the first thereafter.
- day2 and day3 wait until that calendar day, then use the first officer daily. never withholds all living reports.
- hit requires a still-live positive check. reply waits for a same-day outsider claim. urgent permits a live hit at the first officer or the first response to a hit on an officer. These gates apply daily.
- hit1 and guard apply hit and urgent respectively on Day 1 only, then follow first.

The mafia always uses the standard v16 priority for a living non-ally claimant, then Position. The read variant also tests living non-allies against the known civilian script when Night 2 lacks an explicit target. Replay public nomination, call and shortlist extensions at the actual speech prefix, and the ordinary vote at its public information set. Ignore relay extensions in the speech comparison. Sample uniformly among mismatches if nonempty. This adversary knows the exact deterministic civilian extension and ballot rules, no private roles. Verify its predictions against the referee after play. Under day2, hit and never add two Day 1 disguises for undeclared police. Speech replaces only the extension by a civilian's. Full additionally uses the civilian ordinary ballot unless it would target the officer team. Original PK and last words stay intact.

## Analysis

The primary family comprises ten alternatives versus legacy within each of chase and read on 448. Use two-sided paired exact binomial tests of discordant outcomes with Bonferroni over 20 contrasts at 0.05. Report marginal conservative 95% intervals as in v63. Do not pool repeated runs of one opening. Record active declarations, Day 1 exits, Night 2 targets, first-turn information, all pursuing kills, deviations and terminal outcomes. Compare first versus day2 conditional on the first speaker's legitimate information (dead teammate report, live hit, earlier outsider threat to the team, other outsider or none). Secondary analyses include all subgroups, masks, non-legacy pairwise comparisons, smaller boards and mixtures.

Use exact matched policy mixtures for probabilities 0, 1/4, 1/2, 3/4 and 1. Mix first and day2 at the first officer, with the same continuation. No retry on a failed draw. Also switch from natural to forced imitation with that probability per opening for legacy, day2 and hit under pursuit. Store seeded realizations and conditional expectations separately. Opponents do not learn the mixture. Keep a separate v64 Position control for legacy. Reuse a path only before an impossible divergence (no readable evidence or no forced counter opportunity). Validate full executions against expanded results on separate fixtures.

Run python3 -m scripts.run_disclosure_v65 /tmp/v65-replay from the root in Python 3.12. Use the frozen hashes, Git revision and checksums to replay. No API calls, training or equilibrium claim.
