"""Fresh conditional mimicry test. No training or changes to the initial archive."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import gzip, json
from scripts import mimic_v71 as exp

ROOT = Path("results/v71_repair")
CFG = dict(
    exp.CFG,
    police=["protect", "safe", "repair", "sealed_repair"],
    test=[349000000, 3072],
    stress=[350000000, 2048],
)
original = exp.rule.options


def options(prefix, order, team, old, law, u, retain):
    acts, tv = original(prefix, order, team, old, law, u, retain)
    for key, src in [("repair", "safe"), ("sealed_repair", "lock")]:
        if old == max(law, key=law.get):
            src = "protect"
        acts[key], tv[key] = acts[src], tv[src]
    return tuple({k: d[k] for k in CFG["police"]} for d in (acts, tv))


def task(batch):
    with patch.object(exp, "CFG", CFG), patch.object(exp.rule, "options", options):
        return exp.task(batch)


def execute():
    a = exp.assets()
    for f in (Path(__file__), Path("docs/repair_protocol_v71.md")):
        a[str(f.resolve().relative_to(Path.cwd()))] = exp.digest(f)
    ROOT.mkdir(exist_ok=False)
    exp.dump(ROOT / "freeze.json", dict(config=CFG, assets=a))
    files = {}
    with ProcessPoolExecutor(6) as pool:
        for split in ("test", "stress"):
            with patch.object(exp.main, "CFG", CFG):
                idx = exp.main.seeds(split)
            f = ROOT / (split + ".jsonl.gz")
            with gzip.GzipFile(str(f), "wb", mtime=0) as fp:
                for batch in pool.map(
                    task, [idx[i : i + 8] for i in range(0, len(idx), 8)]
                ):
                    for r in batch:
                        fp.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            files[f.name] = exp.digest(f)
            print(split, len(idx), flush=True)
    exp.dump(ROOT / "manifest.json", files)


if __name__ == "__main__":
    execute()
