# Countervote figures

These standalone figures use the archived v56 and v57 comparisons and their v58 regret analysis. The timing diagram describes one possible challenge. It does not assign a probability to a claimant's role.

Run these commands in this directory with Python 3 and pdfLaTeX (TikZ, standalone, Libertine and newtx). The checked-in estimates allow a TeX-only build. Run the Python step in the repository to refresh them from the archives.

```sh
python3 export_data.py
mkdir -p build
for source in fig*.tex; do
    pdflatex -halt-on-error -output-directory=build "$source"
done
```

* **Timing** shows the two actions by the same accused player that qualify for matching.
* **Gains** compares B (ballot), P (nomination) and M (matching) with N (baseline). The four rows vary the forced mafia actions. Position (solid circle) and Uniform (open square) are separate Night 2 policies on separate samples of 8,192 openings. Each policy has its own family of simultaneous 95% secondary intervals. The intervals do not test differences between policies.
* **Regret** reuses the same two samples. Each point is the largest gap to the best of the four fixed rules over the four scripts. Simultaneous 95% bounds cover all eight regrets. This exploratory comparison does not cover other strategies or equilibrium play.

The last three fields of each record in `estimates.tex` give the point, lower endpoint and upper endpoint in percentage points. See the [Position](../protocol_v56.md), [Uniform](../protocol_v57.md) and [regret](../protocol_v58.md) protocols for the estimation procedures.
