"""Freeze simulation, fitted trees and validation choices before the next split."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip
import json
import platform
import sys
from unittest.mock import patch
import sklearn
from sklearn.tree import DecisionTreeClassifier
from scripts import run_adaptation_v66 as sim
from mafia_lab.partial_v67 import FEATURES, candidates, officer_vote, predict
from mafia_lab.policies import teammates
from mafia_lab.engine import Role

CONFIG = Path("configs/partial_v67.json")
CFG = json.loads(CONFIG.read_text())
VAR, H = CFG["variants"], CFG["hunters"]


class Partial(sim.Trial):
    def __init__(self, seed, variant, hunter, trees):
        super().__init__(seed, "last", CFG["noise"], "chase")
        self.timing = "clear_last"
        self.mask = "full"
        self.variant, self.rule, self.trees = variant, hunter, trees
        self.votes67 = []
        self.features = []
        self.equivalent = set(H if trees else ["trail"])

    def vote(self, obs, policy, rng, candidates=None):
        before = len(self.hidden_votes)
        target = super().vote(obs, policy, rng, candidates)
        if len(self.hidden_votes) > before:
            p, original, cover = self.hidden_votes[-1]
            assert candidates is None and p == obs.player and obs.day == 1
            target, record = officer_vote(
                obs, original, cover, self.variant, CFG["keep"], self.seed
            )
            self.votes67.append(record)
            self.ballots[1, False][p] = target
        return target

    def choose_kill(self, obs, policy, rng):
        base = super().choose_kill(obs, policy, rng)
        if not obs.day or self.chases[-1][3]:
            return base
        x = candidates(obs, self.traces)
        choices = {"trail": sim.ranked_target(obs, base, self.traces, False)}
        if self.trees:
            choices.update(
                chase=base,
                joint=sim.ranked_target(obs, base, self.traces, True),
                old=predict(self.trees["full"], x),
                fit=predict(self.trees[self.variant], x),
            )
        else:
            self.features.append(x)
        target = choices[self.rule]
        self.equivalent.intersection_update(
            h for h, p in choices.items() if p == target
        )
        self.nights[-1]["target"] = target
        self.chases[-1][1:3] = ["hidden", target]
        return target


def play(seed, variant, hunter, trees):
    api = Partial(seed, variant, hunter, trees)
    ref = sim.ref
    state = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
    result = ref.continue_game(
        state, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
    )
    roles = "".join(r.value[0] for r in state.roles)
    for day, how, p, pub in api.chases:
        assert roles[p] != "m" and (not pub or p in pub)
    for p, o, c, v, forced, *_ in api.votes67:
        assert roles[p] == "p" and (v is None or roles[v] != "p") and v in (o, c)
    for m in api.audit_reports:
        assert roles[m.speaker] == "m" or (
            roles[m.speaker] == "p" and m.verdict == (roles[m.target] == "m")
        )
    check = state.investigations[0]
    info = dict(
        roles=roles,
        victim=state.deaths[0].player,
        check=check.target,
        hit=check.is_mafia,
        dead=api.first_info["dead_team"],
    )
    assert check.is_mafia == api.first_info["hit"]
    d1 = dict(
        exit=sim.exile(api, 1),
        votes=api.votes67,
        ballots=list(api.ballots[1, False].items()),
        claims=[c for c in api.claims if c[0] == 1],
        flags=api.traces,
    )
    if not trees:
        d1["features"] = api.features
    path = dict(win=result.good_win, hunts=api.chases)
    return info, d1, path, api.equivalent


def one(seed, trees=None, full=False):
    data = {}
    for v in VAR:
        paths, alias = {}, {}
        for h in H if trees else ["trail"]:
            if not full and h in alias:
                continue
            info, day, path, same = play(seed, v, h, trees)
            if not data and not paths:
                fixed = info
            assert info == fixed
            if not paths:
                first = day
            assert day == first
            paths[h] = path
            if not full:
                for k in H:
                    if k in same and k not in paths and k not in alias:
                        alias[k] = h
        data[v] = dict(first=first, paths=paths, alias=alias)
    return dict(seed=seed, info=fixed, data=data)


def get(r, v, h):
    d = r["data"][v]
    return d["paths"][d["alias"].get(h, h)]


def train(rows):
    trees = {}
    for v in VAR:
        X, Y = [], []
        for r in rows:
            for group in r["data"][v]["first"]["features"]:
                for p, row in group.items():
                    assert len(row) == len(FEATURES)
                    X.append(row)
                    Y.append(int(r["info"]["roles"][int(p)] == "p"))
        clf = DecisionTreeClassifier(**CFG["tree"]).fit(X, Y)
        t = clf.tree_
        trees[v] = [
            [
                int(t.feature[i]),
                float(t.threshold[i]),
                int(t.children_left[i]),
                int(t.children_right[i]),
                float(t.value[i][0][1] / t.value[i][0].sum()),
                int(t.n_node_samples[i]),
            ]
            for i in range(t.node_count)
        ]
        from mafia_lab.partial_v67 import leaf

        assert all(
            abs(leaf(trees[v], x) - p) < 1e-10
            for x, p in zip(X, clf.predict_proba(X)[:, 1])
        )
    return trees


def wins(rows):
    return {v: {h: sum(get(r, v, h)["win"] for r in rows) for h in H} for v in VAR}


def select(rows):
    d = wins(rows)
    replies = {v: min(H, key=d[v].get) for v in VAR}
    return dict(
        wins=d, replies=replies, chosen=max(VAR, key=lambda v: d[v][replies[v]])
    )


def read(root, section):
    start, n = CFG[section]
    with gzip.open(root / (section + ".jsonl.gz")) as f:
        rows = [json.loads(line) for line in f]
    assert [r["seed"] for r in rows] == list(range(start, start + n))
    return rows


def assets():
    d = sim.frozen()
    for p in [CONFIG, Path(__file__), Path("docs/partial_protocol_v67.md")]:
        d[str(p.resolve().relative_to(Path.cwd()))] = sim.ref.digest(p)
    return d


def task(job):
    start, trees = job
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        return [one(i, trees) for i in range(start, start + 8)]


def run(root):
    root.mkdir(exist_ok=False, parents=True)
    hashes = assets()
    sim.dump(
        root / "freeze.json",
        dict(
            python=platform.python_version(),
            sklearn=sklearn.__version__,
            assets=hashes,
            config=CFG,
            features=FEATURES,
        ),
    )
    trees = None
    manifest = {}
    with ProcessPoolExecutor(6) as pool:
        for section in ("train", "validation", "test"):
            start, n = CFG[section]
            path = root / (section + ".jsonl.gz")
            with gzip.GzipFile(str(path), "wb", mtime=0, compresslevel=4) as out:
                for j, batch in enumerate(
                    pool.map(task, [(s, trees) for s in range(start, start + n, 8)]), 1
                ):
                    for r in batch:
                        out.write(
                            (json.dumps(r, separators=(",", ":")) + "\n").encode()
                        )
                    if not j % 16:
                        print(section, j * 8, flush=True)
            assert hashes == assets()
            manifest[path.name] = sim.ref.digest(path)
            if section == "train":
                trees = train(read(root, section))
                sim.dump(root / "trees.json", trees)
                manifest["trees.json"] = sim.ref.digest(root / "trees.json")
            if section == "validation":
                sim.dump(root / "selection.json", select(read(root, section)))
                manifest["selection.json"] = sim.ref.digest(root / "selection.json")
            sim.dump(root / "manifest.json", manifest)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
