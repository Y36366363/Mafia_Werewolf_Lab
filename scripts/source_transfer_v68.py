"""Explore source reliability and joint voting under a change of imitation target."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip, json, sys
from pathlib import Path
from unittest.mock import patch
from scripts import run_credibility_v68 as main
from mafia_lab.credibility_v68 import assess
from mafia_lab.engine import Role, speech_order
from mafia_lab.policies import teammates

START, N = 325000000, 1024
MAIN = Path("results/v68")
STYLES = ("credit", "guard", "calibrated", "position")
OPP = ("normal", "middle", "random")


def keys(pair, order):
    t, a, b, x, y, _ = pair
    i, j = order.index(a), order.index(b)
    common = f"{x}-{y}-{int(j==i+1)}"
    return [
        f"s-{x}-{int(i<7)}",
        f"s-{y}-{int(j<7)}",
        common,
        common + f"-{int(order[0]==t)}",
    ]


def fit(rows):
    counts = defaultdict(lambda: [0, 0])
    for r in rows:
        for attack in main.ATTACKS:
            d = r["data"][attack + "-crowd"]["day"]
            pair = d["pairs"][0]
            if not pair:
                continue
            flags = [r["info"]["roles"][p] == "m" for p in pair[1:3]]
            for k, y in zip(
                keys(pair, [p for p, t in d["votes"]]), flags + [all(flags)] * 2
            ):
                counts[k][int(y)] += 1
    return dict(counts)


def risk(counts, k):
    a, b = counts.get(k, [0, 0])
    return (1 + b) / (2 + a + b)


def decide(counts, prefix, sole, ev, style):
    if style not in STYLES[2:]:
        return assess(prefix, sole, ev, style)
    pair = assess(prefix, sole, ev, "crowd")
    if pair:
        k = keys(pair, [p for p, t in prefix])
        if (
            max(risk(counts, j) for j in k[:2]) <= 0.5
            and risk(counts, k[2 + (style == "position")]) < 0.5
        ):
            return pair
    return None


class Transfer(main.Game):
    def __init__(self, seed, style, attack, *args, **kw):
        super().__init__(seed, style, "normal", *args, **kw)
        self.forge = attack

    def vote(self, obs, policy_obj, rng, candidates=None):
        t = super().vote(obs, policy_obj, rng, candidates)
        if (
            obs.role == Role.MAFIA
            and obs.day == 1
            and candidates is None
            and self.forge != "normal"
        ):
            team = teammates(obs)
            order = speech_order(obs)
            reports = set(self.ev[0].values())
            if len(reports) == 1 and obs.player in [p for p in order if p in team][1:3]:
                pool = [p for p in order if p not in team and p not in reports]
                t = (
                    pool[0]
                    if self.forge == "middle"
                    else main.sim.decision_rng(self.seed, 1, "v68_forge").choice(pool)
                )
                self.forgers.append(obs.player)
                self.ballots[1, False][obs.player] = t
        return t


def task(args):
    idx, counts, model = args
    rows = []
    with (
        patch.object(main, "Game", Transfer),
        patch.object(main, "assess", partial(decide, counts)),
        patch.object(main.sim.strategies_v16, "seat_scores", main.sim.seat_scores),
    ):
        for s in idx:
            data = {}
            for op in OPP:
                for st in STYLES:
                    info, d, g = main.game(s, st, op, model)
                    assert info["hit"] and info["roles"][info["victim"]] == "c"
                    data[op + "-" + st] = dict(day=d, path=g)
            rows.append(dict(seed=s, info=info, data=data))
    return rows


def seeds():
    out = []
    for s in range(START, START + 100000):
        if main.core.eligible(s):
            out.append(s)
        if len(out) == N:
            return out
    raise RuntimeError()


def assets():
    a = main.assets()
    for p in [
        Path(__file__),
        Path("docs/source_transfer_protocol_v68.md"),
        MAIN / "test.jsonl.gz",
        MAIN / "learned.json",
    ]:
        a[str(p.resolve().relative_to(Path.cwd()))] = main.sim.ref.digest(p)
    return a


def execute(root):
    root.mkdir(exist_ok=False)
    counts = fit(main.read(MAIN, "test"))
    a = assets()
    main.sim.dump(root / "freeze.json", dict(start=START, n=N, assets=a, counts=counts))
    idx = seeds()
    model = json.loads((MAIN / "learned.json").read_text())
    path = root / "transfer.jsonl.gz"
    with ProcessPoolExecutor(4) as pool, gzip.GzipFile(str(path), "wb", mtime=0) as out:
        for j, rows in enumerate(
            pool.map(task, [(idx[i : i + 8], counts, model) for i in range(0, N, 8)])
        ):
            for r in rows:
                out.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if (j + 1) % 16 == 0:
                print((j + 1) * 8, flush=True)
    assert assets() == a
    main.sim.dump(root / "manifest.json", {path.name: main.sim.ref.digest(path)})


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert f["counts"] == fit(main.read(MAIN, "test"))
    for p, h in f["assets"].items():
        assert main.sim.ref.digest(Path(p)) == h
    assert (
        main.sim.ref.digest(root / "transfer.jsonl.gz")
        == json.loads((root / "manifest.json").read_text())["transfer.jsonl.gz"]
    )
    rows = main.read(root, "transfer")
    assert [r["seed"] for r in rows] == seeds()
    examples = [rows[0], rows[-1]]
    assert (
        json.loads(
            json.dumps(
                task(
                    (
                        [r["seed"] for r in examples],
                        f["counts"],
                        json.loads((MAIN / "learned.json").read_text()),
                    )
                )
            )
        )
        == examples
    )
    results = {}
    for op in OPP:
        for st in STYLES:
            c = Counter()
            for r in rows:
                x = r["data"][op + "-" + st]
                d = x["day"]
                pair = d["pairs"][0]
                assert pair == r["data"][op + "-credit"]["day"]["pairs"][0]
                roles = r["info"]["roles"]
                if pair:
                    actual = all(roles[p] == "m" for p in pair[1:3])
                    if st in STYLES[2:]:
                        k = keys(pair, [p for p, t in d["votes"]])
                        risk_reject = (
                            risk(f["counts"], k[2 + (st == "position")]) >= 0.5
                        )
                        reject = (
                            risk_reject
                            or max(risk(f["counts"], j) for j in k[:2]) > 0.5
                        )
                    else:
                        reject = pair[-1][0] if st == "credit" else any(pair[-1])
                    c["pairs"] += 1
                    c["both_mafia"] += actual
                    c["caught"] += actual and reject
                    c["false"] += not actual and reject
                c["mafia_exit"] += d["exile"] is not None and roles[d["exile"]] == "m"
                c["wins"] += x["path"]["win"]
            results[op + "-" + st] = dict(c)
    return results


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "--run":
        execute(root)
    else:
        print(json.dumps(analyze(root), indent=2))
