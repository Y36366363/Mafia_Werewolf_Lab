import csv, gzip, hashlib, json
from pathlib import Path
import sys

out = Path(sys.argv[1])


def read(v):
    d = Path(__file__).resolve().parents[1] / "workshop/countervotes/results" / f"v{v}"
    f = d / ("pairs.json.gz" if v == 51 else "openings.json.gz")
    assert (
        hashlib.sha256(f.read_bytes()).hexdigest()
        == json.loads((d / "manifest.json").read_text())["files"][f.name]
    )
    return json.load(gzip.open(f))


rules = {"N": "neutral", "B": "ballot_only", "P": "nomination_only", "M": "challenge"}
with (out / "protected.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(
        ["opening"] + [s + "_" + r for s in ["original", "imitation"] for r in "NBM"]
    )
    for i, row in enumerate(read(51)):
        assert len({a["seed"] for a in row.values()}) == 1
        w.writerow(
            [i]
            + [
                row[s + "_" + rules[r]]["win"]
                for s in ["original", "always"]
                for r in "NBM"
            ]
        )
for n, v in [("position", 56), ("uniform", 57)]:
    scripts = ["original", "ballot", "nomination", "combined"]
    with (out / (n + ".csv")).open("w") as f:
        w = csv.writer(f)
        w.writerow(["opening"] + [s + "_" + r for s in scripts for r in rules])
        for i, row in enumerate(read(v)):
            w.writerow(
                [i]
                + [row["arms"][s]["wins"][r] for s in scripts for r in rules.values()]
            )
with (out / "selective.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(
        ["opening"]
        + [
            n + "_" + k
            for n in ["position", "uniform"]
            for k in ["M0", "M1", "M2", "runoff1", "runoff2", "trigger"]
        ]
    )
    for i, row in enumerate(read(60)):
        vals = []
        for n in ["position", "uniform"]:
            a = row["blocks"][n]["combined"]
            vals.extend(
                [a[k]["win"] for k in ["M0", "M1", "M2"]]
                + [int(a[k]["pk"]) for k in ["M1", "M2"]]
                + [int(bool(a["calls"]))]
            )
        w.writerow([i] + vals)
