"""Paired pivotal ballots and civilian cover, conditional and natural splits."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
from contextlib import nullcontext
import gzip, json, platform, sys
from mafia_lab import cover_v69 as cover
from scripts import exposure_v68 as exp

run = exp.run
digest = exp.digest
CONFIG = Path("configs/cover_v69.json")
CFG = json.loads(CONFIG.read_text())
STYLES = CFG["styles"]
HUNTERS = CFG["hunters"]
MODEL = json.loads(exp.LEARNED.read_text())
ROOT = Path("results/v69")


class Covered(run.Game):
    def __init__(self, seed, style, *args, **kwargs):
        self.cover_rule = style
        super().__init__(
            seed, "pivot" if style in ("relative", "strict") else style, *args, **kwargs
        )

    def vote(self, obs, policy_obj, rng, candidates=None):
        n, m = len(self.interventions), len(self.moves)
        t = super().vote(obs, policy_obj, rng, candidates)
        if len(self.interventions) == n:
            return t
        p, old, target, passed, projection, k = self.interventions[-1]
        assert p == obs.player and passed and target == t
        check = cover.screen(obs, self.good, t)
        self.seen.append(dict(check, k=k, old=old, projection=projection))
        if self.cover_rule == "pivot" or check[self.cover_rule]:
            return t
        self.interventions.pop()
        if len(self.moves) > m:
            assert self.moves.pop() == [p, old, t]
        self.ballots[1, False][p] = old
        return old


def play(seed, style, hunter):
    name = "joint" if hunter == "reverse" else hunter
    policy = MODEL if hunter == "history" else {k: dict(action=name) for k in MODEL}
    change = (
        patch.object(run.sim, "ranked_target", cover.latest)
        if hunter == "reverse"
        else nullcontext()
    )
    with change, patch.object(run, "Game", Covered):
        i, d, g, seen = run.game(seed, style, "normal", policy, watch=True)
    attempts = [x for x in seen if isinstance(x, dict)]
    return i, d, g, attempts


def one(seed):
    i, d, g, attempts = play(seed, "pivot", "history")
    row = dict(seed=seed, info=i, pivot=dict(day=d, history=g, attempts=attempts))
    if not attempts:
        assert not d["intervention"]
        return row
    for style in STYLES:
        for hunter in HUNTERS:
            if style == "pivot" and hunter == "history":
                continue
            j, day, path, tried = play(seed, style, hunter)
            assert i == j
            if hunter == "history":
                row[style] = dict(day=day, attempts=tried)
            assert (day, tried) == (row[style]["day"], row[style]["attempts"])
            row[style][hunter] = path
    for style in ("relative", "strict"):
        x = row[style]
        assert x["attempts"][0] == attempts[0]
        if not x["day"]["intervention"]:
            assert all(x[k] == row["guard"][k] for k in ["day", *HUNTERS])
    return row


def task(batch):
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        return [one(s) for s in batch]


def seeds(section):
    start, n = CFG[section]
    if section == "natural":
        return list(range(start, start + n))
    with patch.object(exp, "START", start), patch.object(exp, "N", n):
        return [s for s, _ in exp.seeds()]


def assets():
    a = run.assets()
    for p in (
        Path(exp.__file__),
        exp.LEARNED,
        Path(cover.__file__),
        Path(__file__),
        CONFIG,
        Path("docs/cover_protocol_v69.md"),
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def execute():
    ROOT.mkdir(exist_ok=False)
    a = assets()
    run.sim.dump(
        ROOT / "freeze.json",
        dict(assets=a, config=CFG, python=platform.python_version()),
    )
    files = {}
    with ProcessPoolExecutor(6) as pool:
        for section in ("conditional", "natural"):
            idx = seeds(section)
            path = ROOT / (section + ".jsonl.gz")
            with gzip.GzipFile(str(path), "wb", mtime=0) as fp:
                for j, batch in enumerate(
                    pool.map(task, [idx[i : i + 16] for i in range(0, len(idx), 16)])
                ):
                    for x in batch:
                        fp.write((json.dumps(x, separators=(",", ":")) + "\n").encode())
                    if (j + 1) % 64 == 0:
                        print(section, (j + 1) * 16, flush=True)
            assert a == assets()
            files[path.name] = digest(path)
            run.sim.dump(ROOT / "manifest.json", files)


if __name__ == "__main__":
    execute()
