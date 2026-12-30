# Public Countervotes in 16-Player Mafia

This directory contains the research protocol and reproducibility materials for the countervote experiment. The [v51 protocol](protocol_v51.md) specifies the comparisons and evidence sources. The [project overview](../../docs/rules_and_evidence_v50.md) covers the wider research history.

The study asks whether a civilian decision rule can use a public action from Day 1 to choose between two conflicting vote recommendations on Day 2, and how that rule performs when the mafia can produce the same action.

## Fixed v50 environment

| Setting | Rule used in the study |
|---|---|
| Players and victory | Randomly assign 4 police officers, 4 mafia members, and 8 civilians. The town consists of police and civilians. The town wins when all mafia members are eliminated. The mafia wins when all police officers are eliminated. The game can continue at numerical parity or with no civilians alive. |
| Private information | Police officers know their teammates and share the investigation results. Mafia members know their teammates and therefore know which seats are non-mafia, but cannot distinguish police from civilians. Civilians know their own role. Other information comes from public game events. |
| Night actions | Each team makes one joint choice from the same pre-night state. The police investigate one player and receive a mafia or non-mafia result. The mafia kills one player. An officer killed that night receives that night's investigation result. The referee allows the mafia to kill a teammate, while the main opponent uses a normal non-mafia kill at the opening. |
| Deaths and last words | Roles stay hidden at death. The first three deaths across night kills and daytime eliminations are eligible for last words, provided the game has not ended. Last words can contain false statements. |
| Daytime speech | After any eligible night victim's last words, players speak clockwise from the seat next to the most recent death, skipping dead seats. Each living player has an ordinary speaking turn. Structured actions include investigation reports, nonbinding nominations, and formal recommendations about whom to eliminate. |
| Voting | First-round ballots are irrevocable and public as they are cast, in speaking order. Players can abstain and cannot vote for themselves. A unique plurality is sufficient for elimination. |
| Runoff | Players tied for the most votes each speak once. All living players then vote again in speaking order, limited to eligible tied candidates, or abstain. Another tie or a ballot with no votes produces no daytime elimination. The countervote rule uses the completed ordinary first ballot. |

The day proceeds from night resolution to last words, ordinary speeches, the first ballot, any runoff, and any daytime elimination and last words. Agents use rule-based policies and reproducible random draws. Each agent acts on its own observation and the public history available at that moment. The simulation uses structured messages and votes. Human speech, social familiarity, and LLM judgments are outside this setup. [Frozen v50 protocol](../../docs/response_cost_protocol_v50.md) · [Game scheduler](../../mafia_lab/simulation.py)

## Fixed policy settings

- The plain civilian baseline is v50 `neutral`. It follows the inherited receiver without giving a claimant extra priority for reporting a newly named seat.
- The main opening opponent is the inherited `late_copy` family. It uses `safe_late` positioning, which favors mafia seats late in the resulting speaking order while avoiding a mafia first speaker when possible.
- On Night 2, the returning false claimant prepares a report and vote recommendation using public history, the mafia roster, and its own planned kill. It has no access to the police investigation or Day 2 speeches at that point. A fabricated guilty report leads to a recommendation against the named player. A fabricated clear report leads to a recommendation against the rival claimant.
- Keep the existing private-evidence and legal-target checks, clear-report protection, corroborated guilty reports, and the frozen police response setting `q = 1/2`. This `q` applies to an optional police reply at a specific Day 1 information set. It is neither an identity probability nor the mafia's separate 50% choice between a fabricated guilty report and a clear report. [Returning-claimant protocol](../../docs/returning_sources_protocol_v47.md) · [v50 arm configuration](../../configs/response_cost_v50.json)

## Conditional setup for Day 2

The screening rule looks for exactly two different players who made ordinary investigation reports on Day 1, with distinct target–verdict pairs, and who both survive the day. The archived main comparison uses opening seeds that retain the same claimant pair across the tested Day 1 mafia policies. Eligibility is determined from public events. Actual roles are used to score outcomes after a run.

To study their Day 2 contest, the simulator redirects a Night 2 kill that would remove either claimant to a legal living non-mafia player outside the pair. All qualifying v49 and v50 games required this adjustment. Both original claimants then have an ordinary slot to report. This is a research intervention. The screened fraction does not estimate how often the same situation arises with natural night kills. [Screening and continuation code](../../mafia_lab/returning_sources_v47.py) · [Archived v50 run manifest](../../results/v50/manifest.json)

## What counts as a countervote

Suppose A publicly reports B as mafia on Day 1. B hears the report before B's ordinary turn, nominates A during that turn, and votes for A on the completed first ballot. The bundled rule reads that sequence as one countervote record. The nomination and vote come from the same player.

On Day 2, the rule can act on a civilian's first ballot when the two original claimants still supply different legal recommendations and the inherited receiver has left the choice unresolved. If exactly one claimant was challenged by a qualifying record, the civilian follows the other claimant's current recommendation. If both or neither were challenged, the civilian uses the baseline. The rule does not certify either claimant's role. The mafia can create the same public record by replacing a legal nomination and casting the corresponding ballot. [Countervote receiver](../../mafia_lab/novelty_ablation_v48.py) · [Mafia response policy](../../mafia_lab/adaptive_counter_v49.py)

## Run from this directory

Use Python 3.12 and SciPy from the project's `analysis` dependencies. Give reproduced runs a new output directory to preserve the reference archive.

```sh
python ../../scripts/run_countervote_components_v51.py --output /tmp/mafia-v51-reproduction
python ../../scripts/verify_countervote_components_v51.py /tmp/mafia-v51-reproduction
```

The [reference manifest](results/v51/manifest.json) indexes the frozen inputs, paired outcomes, and replay records.

## Recompute the published figures and tables

The [base R workflow](artwork_r/README.md) checks six tables and the plotted estimates against the frozen results. From `artwork_r`, run `python3 extract.py` followed by `Rscript --vanilla reproduce.R`. Add `--tex` to the R command for the typeset figures and two-page collection.
