"""Select and freeze offline sensitivity cases before calling any model."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
from dataclasses import asdict
import gzip, json, sys
from scripts import run_credibility_v68 as run

ROOT = Path("results/v68")
LEARNED = ROOT / "learned.json"
ATTACKS = run.ATTACKS


def probe(seed, op, model):
    info, day, g, seen = run.game(seed, "pivot", op, model, watch=True)
    if not seen:
        return
    obs, prefix, sole, pair = seen[0]
    target, a, b = pair[:3]
    roles = info["roles"]
    if op == "normal":
        if roles[a] == "m" or roles[b] == "m" or roles[target] != "m":
            return
    elif {a, b} != set(day["forgers"]):
        return
    assert (
        obs.role == run.Role.CIVILIAN and not obs.investigations and not obs.teammates
    )
    assert target != sole and obs.player not in (sole, target)
    choices = []
    for t in [sole, target]:
        j, d, x, events = run.game(
            seed, "pivot", op, model, override=(obs.player, t), watch=True
        )
        assert info == j and events[0][0] == obs
        assert d["votes"][: len(prefix)] == prefix and dict(d["votes"])[obs.player] == t
        choices.append(
            dict(
                target=t,
                exile=d["exile"],
                win=x["win"],
                arm=x["arm"],
                n2=x["hunts"][0][2],
            )
        )
    different = choices[0]["exile"] != choices[1]["exile"]
    swing = choices[0]["win"] != choices[1]["win"]
    return dict(
        seed=seed,
        attack=op,
        actor=obs.player,
        paths=choices,
        pair=pair,
        tier=0 if different and swing else 1 if different else 2 if swing else 3,
        accepted=not any(pair[-1]),
        prefix=prefix,
        alive=obs.alive,
        speech=[asdict(m) for m in obs.messages],
        roles=roles,
        default=g["win"],
    )


def task(args):
    idx, model = args
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        return [r for s in idx for op in ATTACKS if (r := probe(s, op, model))]


def select(records):
    chosen = []
    for ordinary in (True, False):
        group = []
        for i in range(4):

            def key(x):
                side = x["accepted"] if ordinary else x["attack"] == "imitate"
                return (
                    x["tier"],
                    side != (i % 2 == 0),
                    x["seed"],
                    ATTACKS.index(x["attack"]),
                )

            options = [
                r
                for r in records
                if (r["attack"] == "normal") == ordinary
                and r["seed"] not in [c["seed"] for c in chosen]
            ]
            if not options:
                raise ValueError("not enough qualifying records")
            item = min(options, key=key)
            chosen.append(dict(item, alternative="AB"[i % 2]))
    return chosen


def assets():
    a = run.assets()
    for p in (LEARNED, Path(__file__), Path("docs/deliberation_protocol_v68.md")):
        a[str(p.resolve().relative_to(Path.cwd()))] = run.sim.ref.digest(p)
    return a


def execute(root):
    root.mkdir(exist_ok=False)
    a = assets()
    run.sim.dump(root / "freeze.json", dict(assets=a))
    model = json.loads(LEARNED.read_text())
    idx = run.seeds("diagnostic")
    records = []
    path = root / "cases.jsonl.gz"
    with ProcessPoolExecutor(3) as pool, gzip.GzipFile(str(path), "wb", mtime=0) as out:
        for i, batch in enumerate(
            pool.map(task, [(idx[i : i + 8], model) for i in range(0, len(idx), 8)])
        ):
            records.extend(batch)
            for r in batch:
                out.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if (i + 1) % 32 == 0:
                print((i + 1) * 8, len(records), flush=True)
    assert a == assets()
    selected = root / "selected.json"
    run.sim.dump(selected, select(records))
    run.sim.dump(
        root / "manifest.json",
        {p.name: run.sim.ref.digest(p) for p in (path, selected)},
    )


if __name__ == "__main__":
    execute(Path(sys.argv[1]))
