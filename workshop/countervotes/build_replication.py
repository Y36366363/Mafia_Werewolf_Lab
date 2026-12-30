"""Build a self-contained public replication archive from the frozen dependency graph."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
W = Path("workshop/countervotes")
R = W / "results"


def inputs():
    paths = {"LICENSE": ROOT / "LICENSE"}
    studies = [ROOT / R / f"v{i}" for i in (51, 52, 53, 54, 55, 56, 57, 59, 60)]
    for directory in [ROOT / f"results/v{i}" for i in range(41, 51)] + studies:
        freeze = directory / "freeze.json"
        paths[str(freeze.relative_to(ROOT))] = freeze
        for name, h in json.loads(freeze.read_text())["assets"].items():
            paths[name] = ROOT / name
            # The live referee supports later rule variants. Package the
            # archived referee used by this release, retaining the hash check.
            if name in {"mafia_lab/engine.py", "mafia_lab/simulation.py"}:
                paths[name] = directory / "source" / name
            if directory in studies:
                source = directory / "source" / name
                paths[str(source.relative_to(ROOT))] = source
                assert sha256(source.read_bytes()).hexdigest() == h, name
            if name != "scripts/verify_countervote_components_v51.py":
                assert sha256(paths[name].read_bytes()).hexdigest() == h, name
        if directory in studies:
            manifest = directory / "manifest.json"
            for name in ("manifest.json", *json.loads(manifest.read_text())["files"]):
                f = directory / name
                paths[str(f.relative_to(ROOT))] = f
    # A later study should not silently become part of this release.
    for name in (
        "audit_evidence.py",
        "audit_fallback_votes.py",
        "audit_holdouts.py",
        "audit_manuscript_results.py",
        "audit_regret_v58.py",
        "audit_selective_v60.py",
        "audit_v55_transitions.py",
        "power_v60.py",
        "protocol_v58.md",
        "results/evidence_checks.json",
        "results/holdout_checks.json",
        "results/manuscript_checks.json",
        "results/power_v60.json",
        "results/regret_v58.json",
        "results/v55_transitions.json",
        "results/v59_votes.json",
        "results/v60_decisions.json",
        "figures/estimates.tex",
        "figures/fig1-timing.tex",
        "figures/fig2-gains.tex",
        "figures/fig3-regret.tex",
        "figures/intervals.tex",
        "figures/style.tex",
        "figures/export_data.py",
        "figures/README.md",
    ):
        paths[str(W / name)] = ROOT / W / name
    tools = ROOT / W / "replication"
    for pattern in (
        "*.py",
        "*.md",
        "requirements.txt",
        "analysis/*.py",
        "analysis/*.txt",
    ):
        for f in tools.glob(pattern):
            paths[str(f.relative_to(tools))] = f
    return paths


def write_archive(output, folder, files):
    if not folder.isidentifier():
        raise ValueError(folder)
    if "MANIFEST.json" in files:
        raise ValueError("Reserved manifest name")
    hashes = {k: sha256(v).hexdigest() for k, v in sorted(files.items())}
    manifest = (json.dumps(dict(sha256=hashes), indent=2) + "\n").encode()
    with ZipFile(output, "x") as archive:
        for name, data in sorted({**files, "MANIFEST.json": manifest}.items()):
            if Path(name).is_absolute() or any(
                x.startswith(".") for x in Path(name).parts
            ):
                raise ValueError(name)
            archive.writestr(
                ZipInfo(folder + "/" + name), data, compress_type=ZIP_DEFLATED
            )
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_archive(
        args.output, "replication", {k: v.read_bytes() for k, v in inputs().items()}
    )
