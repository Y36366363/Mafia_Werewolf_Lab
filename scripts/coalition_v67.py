"""Conditional first-ballot response to two visible alternative votes."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import gzip
import json
import sys

from mafia_lab.engine import Role, speech_order
from mafia_lab.policies import teammates
from scripts import run_partial_v67 as run
from scripts.analyze_adaptation_v66 import paired

sim = run.sim
SPLITS = {"train": (315000000, 512), "test": (316000000, 1024)}
POLICIES = {"base": 0, "crowd": 0, "one": 1, "two": 2}
OPP = ["normal", "imitate"]
KEYS = [a + "-" + b for a in OPP for b in POLICIES]
FEATURES = run.FEATURES + ("earlier_same", "earlier_anti")
original_features = run.candidates


def augmented(obs, flags):
    out = original_features(obs, flags)
    prefix = Counter()
    anti = 0
    for e in obs.public_events:
        if e.kind != "live_vote" or e.day != 1:
            continue
        ((p, t),) = e.ballots
        if p in out:
            out[p].extend([prefix[t], anti])
        prefix[t] += 1
        anti += int(t in teammates(obs))
    assert all(len(x) == len(FEATURES) for x in out.values())
    return out


def alternative(prefix, target):
    count = Counter()
    for t in prefix:
        if t is not None and t != target:
            count[t] += 1
            if count[t] == 2:
                return t
    return None


class Coalition(run.Partial):
    def __init__(self, seed, key, trees):
        super().__init__(seed, "full", "fit" if trees else "trail", trees)
        self.opp, self.style = key.split("-")
        self.designated = []
        self.triggered = []
        self.key = key

    def vote(self, obs, policy, rng, candidates=None):
        old = super().vote(obs, policy, rng, candidates)
        if obs.day != 1 or candidates is not None:
            return old
        targets = {
            m.target
            for m in obs.messages
            if m.kind == "report" and m.day == 1 and m.context == "day" and m.verdict
        }
        sole = next(iter(targets)) if len(targets) == 1 else None
        prefix = [
            t for e in obs.public_events if e.kind == "live_vote" for _, t in e.ballots
        ]
        choice = (
            alternative(prefix, sole)
            if sole is not None and self.style != "base"
            else None
        )
        team = teammates(obs)
        order = speech_order(obs)
        peers = [p for p in order if p in team]
        new = old
        if obs.role == Role.MAFIA:
            if self.opp == "imitate" and obs.player in peers[:2] and sole is not None:
                new = next(p for p in order if p not in team and p != sole)
        elif obs.role == Role.POLICE and obs.player in peers[: POLICIES[self.style]]:
            self.designated.append(obs.player)
            new = obs.investigations[0].target
            assert obs.investigations[0].is_mafia and new not in team
        elif choice is not None and choice != obs.player:
            self.triggered.append([obs.player, choice])
            if obs.role == Role.CIVILIAN:
                draw = sim.decision_rng(self.seed, 1, "v66_civil", obs.player)
                new = choice
                if draw.random() < self.rate / 100:
                    new = draw.choice(sorted(set(obs.alive) - {obs.player, choice}))
            elif choice in team:
                new = self.hidden_votes[-1][1]
            else:
                new = choice
        assert new not in team
        self.ballots[1, False][obs.player] = new
        return new


def eligible(seed):
    api = run.Partial(seed, "full", "trail", None)
    ref = sim.ref
    s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
    return s.roles[s.deaths[0].player] == Role.CIVILIAN and s.investigations[0].is_mafia


def select(split):
    start, n = SPLITS[split]
    seeds = []
    for i in range(start, start + 100000):
        if eligible(i):
            seeds.append(i)
            if len(seeds) == n:
                return seeds
    raise RuntimeError("not enough deals")


def game(seed, key, tree):
    api = Coalition(seed, key, {"full": tree} if tree else None)
    ref = sim.ref
    s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
    assert s.roles[s.deaths[0].player] == Role.CIVILIAN and s.investigations[0].is_mafia
    with patch.object(run, "candidates", augmented):
        out = ref.continue_game(
            s, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
        )
    assert not any(day == 1 and slot == "day" for day, slot, *_ in api.claims)
    assert all(not pub or t in pub for _, _, t, pub in api.chases)
    g = dict(
        win=out.good_win,
        ballots=list(api.ballots[1, False].items()),
        exile=sim.exile(api, 1),
        hunts=api.chases,
        designated=api.designated,
        triggered=api.triggered,
    )
    if not tree:
        g["first"] = dict(features=api.features)
    return (
        dict(
            roles="".join(x.value[0] for x in s.roles), check=s.investigations[0].target
        ),
        g,
    )


def one(seed, trees):
    data = {}
    for k in KEYS:
        info, g = game(seed, k, None if trees is None else trees[k])
        if not data:
            first = info
        assert info == first
        data[k] = g
    return dict(seed=seed, info=first, data=data)


def task(job):
    seeds, trees = job
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        return [one(i, trees) for i in seeds]


def train(rows):
    with patch.object(run, "VAR", KEYS), patch.object(run, "FEATURES", FEATURES):
        return run.train(rows)


def read(root, split):
    with gzip.open(root / (split + ".jsonl.gz")) as f:
        return [json.loads(l) for l in f]


def assets():
    hashes = run.assets()
    for p in (
        Path(__file__),
        Path("docs/coalition_protocol_v67.md"),
        Path("scripts/analyze_adaptation_v66.py"),
    ):
        hashes[str(p.resolve().relative_to(Path.cwd()))] = sim.ref.digest(p)
    return hashes


def execute(root):
    root.mkdir(exist_ok=False)
    hashes = assets()
    sim.dump(
        root / "freeze.json", dict(splits=SPLITS, assets=hashes, features=FEATURES)
    )
    manifest = {}
    trees = None
    with ProcessPoolExecutor(6) as pool:
        for split in SPLITS:
            seeds = select(split)
            path = root / (split + ".jsonl.gz")
            with gzip.GzipFile(str(path), "wb", mtime=0, compresslevel=4) as out:
                for j, rows in enumerate(
                    pool.map(
                        task,
                        [(seeds[i : i + 8], trees) for i in range(0, len(seeds), 8)],
                    ),
                    1,
                ):
                    for r in rows:
                        out.write(
                            (json.dumps(r, separators=(",", ":")) + "\n").encode()
                        )
                    if j % 16 == 0:
                        print(split, j * 8, flush=True)
            manifest[path.name] = sim.ref.digest(path)
            if split == "train":
                trees = train(read(root, split))
                sim.dump(root / "trees.json", trees)
                manifest["trees.json"] = sim.ref.digest(root / "trees.json")
            assert hashes == assets()
            sim.dump(root / "manifest.json", manifest)


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert f["features"] == list(FEATURES)
    for p, h in f["assets"].items():
        assert sim.ref.digest(Path(p)) == h, p
    for p, h in json.loads((root / "manifest.json").read_text()).items():
        assert sim.ref.digest(root / p) == h, p
    trees = None
    for split in SPLITS:
        rows = read(root, split)
        assert [r["seed"] for r in rows] == select(split)
        assert json.loads(
            json.dumps(task(([rows[0]["seed"], rows[-1]["seed"]], trees)))
        ) == [rows[0], rows[-1]]
        if split == "train":
            trees = train(rows)
            assert trees == json.loads((root / "trees.json").read_text())
    totals = {}
    for k in KEYS:
        c = Counter()
        for r in rows:
            g = r["data"][k]
            check, roles = r["info"]["check"], r["info"]["roles"]
            c["checked_exit"] += g["exile"] == check
            c["mafia_exit"] += g["exile"] is not None and roles[g["exile"]] == "m"
            c["copied_check"] += any(
                roles[p] == "c" and t == check for p, t in g["triggered"]
            )
            c["n2_hit"] += roles[g["hunts"][0][2]] == "p"
            c["n2_designated"] += g["hunts"][0][2] in g["designated"]
            c["wins"] += g["win"]

        def outcomes(name):
            return [x["data"][name]["win"] for x in rows]

        totals[k] = dict(
            c, vs_base=paired(outcomes(k), outcomes(k.split("-")[0] + "-base"))
        )
    return totals


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "--run":
        execute(root)
    else:
        print(json.dumps(analyze(root), indent=2))
