# Result-to-code mapping

Run **A** = `python reproduce.py --analysis` once in the package root to build every numbered table and figure. **Q** = `python run_checks.py` verifies the same numbers on screen. **R(vXX)** = `python reproduce.py --experiment vXX` regenerates just that archive. In the table, input paths are relative to [workshop/countervotes/results/](workshop/countervotes/results/), audits to [workshop/countervotes/](workshop/countervotes/) and output paths to outputs/. Study numbers in script names identify the applicable frozen protocol. Source-level seat indices start at zero. The paper and outputs/estimates/cases.json use one-based seats.

| Paper component | Study and input | Procedure and command | Generated evidence |
|---|---|---|---|
| §3, Figure 1 | Game timing, no statistical input | A, figures/fig1-timing.tex | figures/fig1-timing.pdf when TeX is installed |
| §4.1–4.3, Table 1 | v51 screen.json.gz and pairs.json.gz | A or Q, analysis/export.py and analysis/reproduce.py | tables/T1.txt, estimates/protected.csv |
| §4.4 and daily supplement | v53 paths.json.gz with v51 pairs | A, audit_manuscript_results.py and scripts/audit_countervote_paths_v53.py | estimates/v53.json, manuscript_checks.json and cases.json, seed 244000146 |
| §5.1, zero coverage | v52 screen.json.gz and pairs.json.gz | A, scripts/run_natural_countervotes_v52.py | estimates/v52.json, marginal exact bounds for each script |
| §5.2–5.4 and Table 4 | v54 openings.json.gz | A, scripts/run_natural_countervotes_v54.py and audit_manuscript_results.py | tables/T4.txt, estimates/v54.json and manuscript_checks.json (natural) |
| §6.1–6.2, factorial switches and transitions | v55 openings.json.gz | A, audit_v55_transitions.py | estimates/v55.json and v55_transitions.json |
| §6.3, Table 2 | v56 and v57 openings.json.gz | A or Q, audit_holdouts.py and analysis/reproduce.py | tables/T2.txt, estimates/holdout_checks.json, position.csv and uniform.csv |
| Figure 2 | v56 and v57, four scripts each | A, figures/export_data.py checked against paired contrasts | tables/F2.txt, figures/estimates.tex and fig2-gains.tex |
| §7 and Figure 3 | v58 reuses v56 and v57 separately | A or R(v58), audit_regret_v58.py | estimates/regret_v58.json, tables/F3.txt and figures/fig3-regret.tex |
| §8.1 and Table 5 | v59 openings.json.gz | A, scripts/run_fallback_v59.py and audit_fallback_votes.py | tables/T5.txt, estimates/v59.json and v59_votes.json |
| Planning for §8.2 | v59_votes.json, v59 manifest and experiment_v60.json | A, power_v60.py | estimates/power_v60.json, marginal planning scenarios |
| §8.2–8.3 and Table 3 | v60 openings.json.gz | A or Q, analysis/reproduce.py and audit_selective_v60.py | tables/T3.txt, estimates/selective.csv and v60.json |
| §8.4, vote prefixes and runoff reversals | v60 openings.json.gz and cases.json.gz | A, run_checks.py and audit_evidence.py | tables/Sec.txt, estimates/v60_decisions.json, evidence_checks.json and cases.json |
| Table 6 and final supplement paragraph | v60 openings.json.gz | A, scripts/run_selective_v60.py and audit_evidence.py | tables/T6.txt, estimates/v60.json and evidence_checks.json |

## Reading the tables

Differences and limits are in percentage points. In T1, change subtracts imitation from Original. T2 reports the M−B advantage under Ballot minus that under Combined, then the M−P advantage under Nomination minus that under Original. T3 lists M0, M1 and M2 wins, followed by gains/losses and projected bounds against each comparator. The four projected intervals form one primary family.

T4 orders each row by night policy and opponent, returns, eligible openings, N/B/M wins, then B−N and M−N. Each numerical effect in the appendix files is a triple (estimate, lower, upper). T5 gives M0/M1 wins, gains, losses, M1−M0 and the Combined-minus-Ballot interaction on the Combined row. T6 gives M2 minus the comparator under Ballot, the reduction in loss from adding forced nomination, and the two exploratory signed-tail endpoints for Combined. See the protocol for each family. The unadjusted p-values in the audit are descriptive only.

For example, in v60/cases.json.gz select position_gain_M1 (258000187). Under M2 the votes on seats 4 and 12 tie at five, then seat 12 receives ten runoff votes. In position_loss_M1 (258002653), seat 9 leaves without a runoff. Compare M1 with M2 in each. The runoffs are post-decision observations.

## Optional transcript checks

For the v54 counts of individual challenges on N paths, run the first command below from the package root. It replays eligible openings and includes position_challenges_on_N, excluded from quick verification. Compare with results/manuscript_checks.json inside workshop/countervotes. The second checks the v55 changed-winner histories against results/v55_transitions.json. These commands print JSON to standard output.

~~~sh
python -B -m workshop.countervotes.audit_manuscript_results --replay-position
python -B -m workshop.countervotes.audit_v55_transitions --replay
~~~

## Historical inputs

The preserved study files may mention an earlier manuscript's numbering, background reports or a previous plot. Use this map for the present paper. Relative links to background work outside the study and the superseded regret PDF are archival references. The current Figure 3 is rebuilt from the paired records. No earlier outcome file is needed beyond the included inputs.
