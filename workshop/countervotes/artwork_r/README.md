# Reproducing the three figures and six tables

**Strategic Imitation of Public Votes in a Hidden-Role Game**

The portable ZIP includes the input CSVs and the original TikZ sources. Extract it before running these commands. In a repository checkout, run `python3 extract.py` once in this directory to create the CSVs. The portable ZIP skips that step.

## Base R

Run from the extracted directory. R 4.4.1 was used for verification. No R packages, network access, simulation or random draws are needed.

    Rscript --vanilla reproduce.R

The program recomputes the results and checks all 21 table rows against reference.tex and all 32 estimate and interval triples against figures/estimates.tex. It exits with an error on any discrepancy. In RStudio, set the working directory to the extracted folder and run source("reproduce.R").

The output directory contains three vector PDF figures drawn by R, a numeric intervals.csv, six table CSVs with formatted intervals, and six LaTeX table bodies. The CSVs use percentage points for effects and bounds. An empty interaction cell on the Ballot row of table 5 is intentional. Table 6 reports the two sensitivity endpoints only in the final column.

## Matching the paper's typography

    Rscript --vanilla reproduce.R --tex

This also runs pdfLaTeX on the original TikZ designs using estimates recomputed by R. The three publication PDFs are under output/figures. The two-page collection is output/figures_and_tables.pdf. The R graphics directly in output use the same intervals but have different type and spacing. Figure 1 illustrates the game protocol and has no empirical values.

Use a full TeX Live installation with standalone, TikZ, libertine, newtx, geometry, caption and booktabs. If macOS selects a smaller TinyTeX installation first, use the following command with MacTeX installed.

    PATH="/Library/TeX/texbin:$PATH" Rscript --vanilla reproduce.R --tex

The two-page collection can also be built by compiling the three figure sources inside output/figures, then compiling output/figures_and_tables.tex twice from output. PDF creation times may differ across builds.

## Input dictionary

Each row represents one opening, with the outcomes in that row paired. Within a file, the seed identifies the opening. Each outcome is 1 for a town win and 0 for a mafia win. Never join different files on row number. Returned and eligible are opening indicators. Night labels denote Night 2 targeting. The script labels Original, Nomination, Ballot and Combined denote the four settings of the nomination and first-ballot switches. In the earlier studies, always is the imitation script.

N uses the baseline. B checks the countervote, P checks the nomination and M requires both from the same player against the same accuser. With two matching challenges M0 falls back to N. M1 randomizes independently between the recommended targets. M2 keeps a vote outside those targets and otherwise uses the same draw as M1.

| Output | Input | Unit and calculation |
| --- | --- | --- |
| Table 1 | v51, 2,712 | Screened openings, signed-tail family of 24 probabilities |
| Table 2 | v56 and v57, 8,192 each | Two paired interactions per block, 8 tails per block |
| Figure 2 | v56 and v57 | Gains over N, 32 tails per block |
| Figure 3 | Same two blocks, v58 analysis | Maximum regret including the option to keep the same rule, 96 tails jointly |
| Table 3 | v60, 16,384 | Four paired contrasts, projection of binomial intervals for disagreement and conditional win probability |
| Table 4 | v54, 8,192 | All openings, 144 tails including the other comparisons in the original family |
| Table 5 | v59, 8,192 | First fallback and its interactions, 16 tails |
| Table 6 | v60 | Secondary contrasts, 24 tails. Exploratory sensitivity family, 8 tails |

All intervals use the paper's simultaneous 95% procedures. Repeated uses of a block are analyses of the same openings. This bundle reproduces displays from paired observations. It does not simulate games or verify individual transcripts.

## Optional extraction from the original archives

The standard-library Python helper accepts a results directory containing the six study folders and their manifest.json files. The source filenames and SHA-256 values appear in data/sources.csv. To recreate the CSVs from a separate full replication archive, run the following in a fresh copy of this folder.

    python3 extract.py /path/to/workshop/countervotes/results
    Rscript --vanilla reproduce.R --tex

Both commands write only to data or output. For new experiments, use a separate directory and new references. The checks here are specific to the frozen study.
