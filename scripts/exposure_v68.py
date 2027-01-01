"""Independent check of selective voting after a police versus civilian first death."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip, json, sys
from pathlib import Path
from unittest.mock import patch
from scripts import run_credibility_v68 as run

START, N = 326000000, 4096
LEARNED = Path("results/v68/learned.json")
digest = run.sim.ref.digest


def seeds():
    ref = run.sim.ref
    groups = Counter()
    for seed in range(START, START + 200000):
        api = run.core.run.Partial(seed, "full", "trail", None)
        s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
        role = s.roles[s.deaths[0].player].value[0]
        if groups[role] < N and s.investigations[0].is_mafia:
            yield seed, role
            groups[role] += 1
        if groups["p"] == groups["c"] == N:
            return
    raise RuntimeError("insufficient openings")


def task(batch):
    rows = []
    model = json.loads(LEARNED.read_text())
    joint = {k: {"action": "joint"} for k in model}
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for seed, role in batch:

            def branch(style, selector):
                return run.game(seed, style, "normal", selector)

            i, d, g = branch("pivot", model)
            assert i["roles"][i["victim"]] == role and i["hit"]
            r = dict(seed=seed, role=role, info=i, pivot=d, history=[g])
            if d["intervention"]:
                j, e, h = branch("guard", model)
                assert i == j
                r["guard"] = e
                r["history"].append(h)
                for name, selector in (("trail", None), ("joint", joint)):
                    r[name] = []
                    for st, day in (("pivot", d), ("guard", e)):
                        a, b, c = branch(st, selector)
                        assert a == i and b == day and c["arm"] == name
                        r[name].append(c)
            rows.append(r)
    return rows


def execute(root):
    root.mkdir(exist_ok=False)
    a = run.assets()
    for path in [LEARNED, Path(__file__), Path("docs/exposure_protocol_v68.md")]:
        a[str(path.resolve().relative_to(Path.cwd()))] = digest(path)
    run.sim.dump(root / "freeze.json", dict(start=START, n=N, assets=a))
    data = root / "exposure.jsonl.gz"
    idx = list(seeds())
    with ProcessPoolExecutor(6) as pool, gzip.GzipFile(str(data), "wb", mtime=0) as fp:
        for j, rows in enumerate(
            pool.map(task, [idx[i : i + 16] for i in range(0, len(idx), 16)])
        ):
            for r in rows:
                fp.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if (j + 1) % 64 == 0:
                print((j + 1) * 16, flush=True)
    run.sim.dump(root / "manifest.json", {data.name: digest(data)})


def analyze(root):
    freeze = json.loads((root / "freeze.json").read_text())
    assert freeze["start"] == START and freeze["n"] == N
    for p, h in freeze["assets"].items():
        assert digest(Path(p)) == h
    for p, h in json.loads((root / "manifest.json").read_text()).items():
        assert digest(root / p) == h
    rows = run.read(root, "exposure")
    assert list(seeds()) == [(r["seed"], r["role"]) for r in rows]
    out = {}
    for role in "cp":
        group = [r for r in rows if r["role"] == role]
        acted = [r for r in group if "guard" in r]
        sample = [group[0], acted[0], acted[-1], group[-1]]
        assert (
            json.loads(json.dumps(task([(x["seed"], role) for x in sample]))) == sample
        )
        s = dict(
            n=len(group),
            acts=len(acted),
            wins=sum(r["history"][0]["win"] for r in group),
        )
        s["changed"] = sum(r["pivot"]["exile"] != r["guard"]["exile"] for r in acted)
        for name in ("history", "trail", "joint"):
            c = Counter()
            for r in acted:
                actor, old, target, passed, proj, k = r["pivot"]["intervention"][0]
                assert passed and r["guard"]["votes"][k] == [actor, old]
                assert r["pivot"]["votes"][:k] == r["guard"]["votes"][:k]
                a, b = r[name]
                hits = [x["hunts"][0][2] for x in (a, b)]
                assert all(not x["hunts"][0][3] for x in (a, b))
                for k, t in zip(("pivot", "guard"), hits):
                    c[k + "_actor"] += actor == t
                    c[k + "_police"] += r["info"]["roles"][t] == "p"
                c["new_actor"] += hits[0] == actor != hits[1]
                c["gain"] += a["win"] > b["win"]
                c["loss"] += a["win"] < b["win"]
            s[name] = c
        out[role] = s
    return out


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if "--run" in sys.argv:
        execute(root)
    else:
        print(json.dumps(analyze(root), indent=2))
