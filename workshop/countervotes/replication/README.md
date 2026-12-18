# Strategic Imitation of Public Votes in a Hidden-Role Game

Can a civilian learn more from a public ballot by checking who nominated whom first? These simulations test what happens when the accused can imitate both actions and when a vote outside the two recommendations changes a runoff.

**Start here.** Unpack the ZIP and open a terminal in the directory containing this README and MANIFEST.json. Use CPython 3.12.3 for the closest replay. In an activated, clean virtual environment run

~~~sh
python -m pip install -r requirements.txt
python run_checks.py
python reproduce.py --analysis
~~~

The first check takes roughly a minute on a laptop. Look for PASS and four T3 intervals. Analysis writes the six tables, plot inputs and case counts under outputs/. For a fresh simulation use `python reproduce.py --experiment v60` (minutes) or `python reproduce.py --full` (allow about an hour). No credentials, repository, external dataset, network access after installation or GPU are required. See [the result map](RESULTS.md) for individual claims.

## Overview and research questions

1. Which partial imitation strategies leave a useful check on a vote?
2. How much could choosing a rule before seeing the opponent cost relative to the best fixed rule for that script?
3. If both claimants face challenges, does the way civilians resolve that conflict affect town wins?

The observations are simulated openings. Files under workshop/countervotes/ retain the original protocols, names and relative paths. The simulator lives in mafia_lab/, the historical drivers in scripts/, and the study summaries and paired records in workshop/countervotes/results/. The root results/ directory holds inherited inputs. Use the commands here in preference to historical instructions embedded in snapshots. Some frozen background links concern earlier work outside the package.

## Game rules

Each deal assigns four officers, four mafia members and eight civilians to 16 seats. The town wins at the last mafia death and loses at the last officer death. Parity alone does not end play. Officers know their team and share one binary investigation per night. The mafia know their team and jointly kill one player. Both choices use the pre-night state. Deaths leave roles hidden. Up to three deaths permit last words if play continues.

Living players speak clockwise after the latest death. Reports, nonbinding nominations and recommendations are distinct. Players cast public, irrevocable votes in order. They may abstain and cannot vote for themselves. A unique plurality eliminates a player. Tied leaders speak once each and face one restricted runoff. A further tie or empty vote eliminates nobody.

## Agent policies

An accused player can challenge an accuser after hearing a guilty report before their own ordinary turn. On Day 2 two original claimants must return and make different admissible recommendations. Private evidence and existing higher-priority checks still apply. N uses the baseline. B recognizes a first ballot against the accuser, P a timely nomination, and M requires both by the same person. A single challenge favors the other claimant's recommendation. With zero or two, M falls back to N.

Under two challenges M0 is M, M1 draws independently and uniformly between the calls, and M2 draws only if the voter's current baseline already selects either call. Otherwise it preserves that choice, including abstention. M2 reads the public history at the actual turn. It never reads a parallel game.

Original leaves both mafia actions to the inherited policy. Nomination or Ballot forces the named action for an eligible accused non-spokesperson. Combined forces both. An unforced action can still occur. Earlier files use 'always' for imitation and 'challenge' for matching. See [opening rules](workshop/countervotes/README.md) and the individual protocols for exact eligibility.

## Experimental design and random seeds

| Study | First seed | Openings | Comparison |
|---|---:|---:|---|
| v51 | 244000000 | 8192 | Screen to 2712. Redirect Night 2 kills of either claimant |
| v52 | 246000000 | 8192 | Screen to 2720. Default targets a public non-teammate claimant |
| v53 | v51 | reused | Daily paths for the same 2712 openings and six arms |
| v54 | 248000000 | 8192 | Default, Position (speaking order), Influence (public agreement) |
| v55 | 250000000 | 8192 | Two mafia switches crossed under Position |
| v56 | 252000000 | 8192 | Four civilian rules under Position |
| v57 | 254000000 | 8192 | Uniform living non-mafia victim on Night 2 |
| v58 | v56 and v57 | reused | Maximum regret within each separate block |
| v59 | 256000000 | 8192 | M1 vs M0, two night policies and two scripts |
| v60 | 258000000 | 16384 | M2 vs M0 and M1 in the same four environments |

Seeds increase by one in each block. The eight blocks contain 73,728 distinct opening seeds. Smoke blocks are excluded. Within a block, outcomes share opening randomness. The unit of inference is one paired opening. Do not count individual votes, reused samples or logical arms as independent. The last block has twelve outcomes per opening. Unchanged branches may share execution.

## Software requirements and installation

Use a standard 64-bit CPython installation. NumPy 1.26.4 and SciPy 1.16.3 are pinned. From the unpacked directory on macOS or Linux run

~~~sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
~~~

On Windows, use `py -3.12 -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` in PowerShell. Do not use Python optimization flags. For optional PDF figures, install pdfLaTeX with standalone, TikZ, Libertine and newtx. A complete TeX Live installation works. No TeX installation is needed to verify numbers.

## Quick verification

`python run_checks.py` checks the package digest list, frozen inputs, all nine study manifests, disjoint seed ranges and the v53 pairing. It reconstructs the paper statistics from archived records, checks the individual draws, computes regret and runoff counts, and checks the expected text and figure data. It runs no full simulation. A failure exits with an error. MANIFEST.json covers every distributed payload except itself. It detects accidental changes and provides no independent authentication.

## Reproducing tables and figures

`python reproduce.py --analysis` repeats the checks and creates the following files.

- outputs/tables/ contains T1–T6, F2, F3 and Sec (runoffs) as plain text. [Column definitions](RESULTS.md) follow the manuscript.
- outputs/estimates/ contains paired CSV extracts, JSON summaries, audits and one-based case tallies. Opening indices in the CSV files are local to each file. Full seeds are in the archives.
- outputs/figures/ contains the diagram and plot sources. If TeX is available the command also compiles the three PDFs. Check outputs/verification_report.txt for compilation status. To retry, enter outputs/figures/ and run `pdflatex -halt-on-error fig2-gains.tex` or substitute the other figure names.
- The analysis replaces derived files only. The TeX typesetting of manuscript tables is separate. The optional claimant count on the v54 N path requires a targeted replay described in the result map.

## Full simulation replay

~~~sh
python reproduce.py --experiment v60 --workers 6
python reproduce.py --full --workers 6
~~~

Choose one command. Any v51 through v60 is accepted. Each job uses a temporary copy and overlays its own frozen source files. Parent hashes preserve the inherited policy chain. The v51 snapshot includes its original verifier. A later verifier at scripts/verify_countervote_components_v51.py handles omitted zero counts. The simulator is unchanged. For v53 the input is always the archived v51 cohort. v58 reruns only the analysis on v56 and v57. Full mode checks each job against fixed references so changes cannot propagate silently.

Each run creates a new directory under outputs/replays/. A successful comparison writes verification_report.txt and prints PASS. A mismatch stops execution. Check the named file or JSON location. Compare payloads by SHA-256 first, then decompressed bytes for gzip or JSON content with absolute tolerance 1e-10 for floating-point differences. Environment labels and measured elapsed time may differ. Frozen source and configuration checks remain exact. Different Python builds may change random streams or serialized data. Use the pinned environment to investigate mismatches.

## Statistical methods

Town wins score one. Divide the difference between paired gains and losses by the number of openings, then multiply by 100 for percentage points. For signed differences we bound positive and negative tail probabilities with exact binomial limits and Bonferroni correction within the specified families. Regret maximizes the gap from each other fixed rule over the four scripts, including zero. The benchmark sees only the script.

For the four primary v60 gains, let d be the probability of a winner change and p the conditional probability of an M2 gain given a change. Project separate exact binomial intervals through d(2p−1) at all four corners. The per-tail errors are 0.00125 for d and 0.005 for p. The secondary family and exploratory signed-tail sensitivity check are separate. The protocols document each family.

## Expected results

| Combined script | Town gain in percentage points | Simultaneous 95% interval |
|---|---:|---:|
| Position, M2 minus M0 | 1.868 | [1.437, 2.324] |
| Uniform, M2 minus M0 | 0.696 | [0.345, 1.130] |
| Position, M2 minus M1 | 0.299 | [0.127, 0.517] |
| Uniform, M2 minus M1 | 0.098 | [−0.035, 0.298] |

## Computational requirements

An isolated Python 3.12.3 environment on an ARM laptop took about 39 seconds for the analysis including three PDFs during concurrent work. A replay with eight workers took about 136 seconds for v51 and 67 seconds for v52. Budget roughly 5–15 minutes for v60 and 30–60 minutes for the full series with six workers. These are planning estimates. Allow 8 GB of RAM and 1 GB of free space excluding TeX. Reduce workers on smaller machines. A full replay runs the studies sequentially.

## Limitations

These comparisons concern fixed policies and simulated deals. Regret is exploratory and covers N, B, P and M only. Default can remove the decision altogether. The protected contrast is conditional on screening and redirection. No comparison establishes equilibrium play, human behavior or a causal effect of runoff eligibility alone. An interval spanning zero leaves the incremental Uniform gain over M1 unresolved.
