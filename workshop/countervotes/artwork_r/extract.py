"""Build portable paired R inputs from the six checksum-verified game archives."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RESULTS = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "results"
OUT = HERE / "data"
RULES = dict(N="neutral", B="ballot_only", P="nomination_only", M="challenge")


def project(v, row):
    if v == 51:
        yield "seed", row["original_neutral"]["seed"]
        for opponent in ("original", "always"):
            for r in "NBM":
                arm = row[opponent + "_" + RULES[r]]
                assert arm["seed"] == row["original_neutral"]["seed"]
                yield opponent + "_" + r, arm["win"]
        return
    yield "seed", row["seed"]
    if v == 54:
        for mode in ("default", "position", "influence"):
            for opponent in ("original", "always"):
                arm = row["modes"][mode][opponent]
                key = mode + "_" + opponent + "_"
                yield key + "returned", int(arm["survives"] and arm["reports"] == arm["pair"])
                yield key + "eligible", int(arm["eligible"])
                for r in "NBM":
                    yield key + r, arm["wins"][RULES[r]]
    elif v in (56, 57):
        for script in ("original", "nomination", "ballot", "combined"):
            for r, rule in RULES.items():
                yield script + "_" + r, row["arms"][script]["wins"][rule]
    else:
        for mode in ("position", "uniform"):
            for script in ("ballot", "combined"):
                arm = row["blocks"][mode][script]
                for r in (("M0", "M1") if v == 59 else ("M0", "M1", "M2")):
                    yield mode + "_" + script + "_" + r, arm[r]["win"]


def export(v):
    folder = RESULTS / f"v{v}"
    src = folder / ("pairs.json.gz" if v == 51 else "openings.json.gz")
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    if digest != json.loads((folder / "manifest.json").read_text())["files"][src.name]:
        raise ValueError(f"Invalid archive for v{v}")
    with gzip.open(src, "rt") as stream:
        rows = json.load(stream)
    name = f"v{v}.csv"
    with (OUT / name).open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(dict(project(v, rows[0])).keys())
        for row in rows:
            writer.writerow([int(value) for field, value in project(v, row)])
    print(name, len(rows))
    return [name, len(rows), f"v{v}/{src.name}", digest]


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    manifest = [export(v) for v in (51, 54, 56, 57, 59, 60)]
    with (OUT / "sources.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["file", "rows", "source", "source_sha256"])
        writer.writerows(manifest)
