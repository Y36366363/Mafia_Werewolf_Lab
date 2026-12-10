# Reproduce the Natural Day 2 Audit

The [v52 protocol](protocol_v52.md) and [configuration](experiment_v52.json) define the comparison. From the repository root, use Python 3.12 and the project's SciPy analysis dependency.

```sh
python scripts/run_natural_countervotes_v52.py --output /tmp/mafia-v52-reproduction
python scripts/run_natural_countervotes_v52.py --verify --output /tmp/mafia-v52-reproduction
```

Use `--smoke` with a separate output path to run the 96-seed preflight. The [reference manifest](results/v52/manifest.json) lists the frozen inputs and archive hashes. The screen records Day 1 pair eligibility and the natural Night 2 choice for each opponent. The paired-outcome file contains any natural survivor comparisons. The case file contains natural and protected traces for the first matched seed. Recipient and target seats in these files are zero-indexed.
