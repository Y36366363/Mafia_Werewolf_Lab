"""Replay a frozen experiment or regenerate the paper analyses."""

import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent
W = Path("workshop/countervotes")
R = W / "results"
VERSIONS = [f"v{i}" for i in range(51, 61)]


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def integrity():
    if not __debug__:
        raise RuntimeError("Assertions are required. Run without -O.")
    files = json.loads((ROOT / "MANIFEST.json").read_text())["sha256"]
    for name, value in files.items():
        if sha(ROOT / name) != value:
            raise ValueError(f"Unexpected SHA-256 for {name}")
    print(f"Verified {len(files)} package files.", flush=True)


def compare(a, b, key=""):
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        for k in a:
            compare(a[k], b[k], f"{key}/{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            compare(x, y, f"{key}/{i}")
    elif (
        isinstance(a, float)
        and isinstance(b, float)
        and math.isclose(a, b, rel_tol=0, abs_tol=1e-10)
    ):
        return
    elif a != b or type(a) != type(b):
        raise ValueError(f"Mismatch at {key}: {str(a)[:90]} vs {str(b)[:90]}")


def execute(root, file, *args):
    env = dict(
        os.environ,
        PYTHONPATH=str(root),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
    return subprocess.check_output(
        [sys.executable, file, *args], cwd=root, env=env, text=True
    )


def replay(v, workers):
    start = time.monotonic()
    out = ROOT / "outputs" / "replays"
    out.mkdir(exist_ok=True, parents=True)
    dest = Path(tempfile.mkdtemp(prefix=v + "-", dir=out))
    print(f"Starting {v} in outputs/replays/{dest.name}", flush=True)
    if v == "v58":
        value = execute(ROOT, W / "audit_regret_v58.py")
        (dest / "regret_v58.json").write_text(value)
        compare(
            json.loads(value), json.loads((ROOT / R / "regret_v58.json").read_text()), v
        )
    else:
        ref = ROOT / R / v
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in (
                "scripts",
                "mafia_lab",
                "configs",
                "docs",
                "results",
                "workshop",
                "tests",
            ):
                shutil.copytree(
                    ROOT / name,
                    work / name,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
            # Restore this study's exact assets, including the pre-correction v51 verifier.
            shutil.copytree(ref / "source", work, dirs_exist_ok=True)
            runner = next(
                (work / "scripts").glob(
                    ("audit" if v == "v53" else "run") + "_*_" + v + ".py"
                )
            )
            target = dest / "archive"
            execute(work, runner, "--workers", str(workers), "--output", target)
        old, new = (
            json.loads((p / "manifest.json").read_text()) for p in (ref, target)
        )
        hashes = old.pop("files")
        generated = new.pop("files")
        for manifest in (old, new):
            manifest.pop("elapsed", None)
        compare(old, new, v)
        assert hashes.keys() == generated.keys()
        for name, expected in hashes.items():
            path = target / name
            assert sha(path) == generated[name], name
            if generated[name] == expected:
                continue
            if name.endswith(".gz"):
                assert gzip.decompress(path.read_bytes()) == gzip.decompress(
                    (ref / name).read_bytes()
                ), name
            else:
                left, right = (json.loads(p.read_text()) for p in (ref / name, path))
                if name == "freeze.json":
                    for key in ("python", "scipy"):
                        left.pop(key, None)
                        right.pop(key, None)
                compare(left, right, f"{v}/{name}")
            print(f"{v} {name}: equivalent content, different bytes")
        for rel, h in json.loads((ref / "freeze.json").read_text())["assets"].items():
            assert sha(target / "source" / rel) == h, rel
        print(
            f"{v}: {sum(generated[k]==h for k,h in hashes.items())}/{len(hashes)} payloads byte identical"
        )
    message = f"{v} PASS in {time.monotonic()-start:.1f}s"
    (dest / "verification_report.txt").write_text(message + "\n")
    print(message, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--analysis", action="store_true")
    modes.add_argument("--experiment", choices=VERSIONS)
    modes.add_argument("--full", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Specify at least one worker")
    integrity()
    if args.analysis:
        from run_checks import check

        check(True)
    else:
        for v in VERSIONS if args.full else [args.experiment]:
            replay(v, args.workers)


if __name__ == "__main__":
    main()
