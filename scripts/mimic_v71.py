"""Single-trajectory training, then paired frozen-policy holdouts."""

from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import gzip, json, platform
from mafia_lab import mimic_v71 as rule
from scripts import late_ally_v70 as late

main, lab, run = late.main, late.lab, late.run
CONFIG = Path("configs/mimic_v71.json")
CFG = json.loads(CONFIG.read_text())
ROOT = Path("results/v71")
digest, dump = main.digest, run.sim.dump


def call(prefix, ev, p):
    targets = set(ev[0].values())
    pair = run.assess(
        prefix, next(iter(targets)) if len(targets) == 1 else None, ev, "guard"
    )
    if pair and pair[0] != p:
        return pair[0]


def signals(obs, traces):
    assert obs.role == run.Role.MAFIA and not obs.investigations and obs.day == 1
    ev = run.evidence(obs)
    votes = next(
        e.ballots for e in obs.public_events if e.day == 1 and e.kind == "vote"
    )
    votes = sorted(
        votes, key=lambda b: (b[0] - obs.deaths[0].player) % obs.rules.n_players
    )
    flags = dict(traces)
    for k, (p, t) in enumerate(votes):
        if p not in obs.alive or p in run.teammates(obs):
            continue
        q = call(votes[:k], ev, p)
        if q is not None:
            flags[p] = [flags.get(p, [False])[0], q != t]
    return flags


class Mimic(late.Late):
    def vote(self, obs, policy_obj, rng, candidates=None):
        n, m = len(self.hidden_votes), len(self.interventions)
        old = lab.Covered.vote(self, obs, policy_obj, rng, candidates)
        if n == len(self.hidden_votes):
            return old
        actor, _, proposal = self.hidden_votes[-1]
        prefix = [
            b for e in obs.public_events if e.kind == "live_vote" for b in e.ballots
        ]
        order = run.speech_order(obs)
        assert order[len(prefix)] == actor and self.rate == 10
        t = call(prefix, self.ev, actor)
        center = proposal if t is None else t
        law = rule.civilian(order, actor, center, self.rate / 100)
        u = run.sim.decision_rng(self.seed, 1, "v71_vote", actor).random()
        keep = m != len(self.interventions)
        choices, tv = rule.options(prefix, order, run.teammates(obs), old, law, u, keep)
        self.seen.append(
            dict(
                kind="candidate",
                actor=actor,
                k=len(prefix),
                old=old,
                center=center,
                keep=keep,
                options=choices,
                tv=tv,
            )
        )
        t = choices[self.style70]
        self.ballots[1, False][actor] = t
        return t

    def choose_kill(self, obs, policy, rng):
        t = super().choose_kill(obs, policy, rng)
        if obs.day == 1 and not self.chases[-1][3]:
            opts = self.seen[-1]["options"]
            opts["prefix"] = run.sim.ranked_target(
                obs, self.position70, signals(obs, self.traces), True
            )
            t = opts[self.hunt70]
            self.chases[-1][2] = self.nights[-1]["target"] = t
        return t


@contextmanager
def context():
    with (
        patch.object(main, "Ally", Mimic),
        patch.object(main, "CFG", CFG),
        patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores),
    ):
        yield


def task(batch):
    with context():
        return [main.one(s) for s in batch]


def train(index, log=None):
    start = CFG["online"] + index * CFG["length"]
    arms = [CFG["pool"], CFG["mafia"]]
    agents = [
        rule.Learner(len(a), f"v71/{index}/{i}", CFG["eta"], CFG["explore"])
        for i, a in enumerate(arms)
    ]
    totals = [[0.0] * len(a) for a in arms]
    records = []
    snapshots = []
    with context():
        for k in range(CFG["length"]):
            probs = [a.probabilities() for a in agents]
            if k % CFG["snapshot"] == 0:
                snapshots.append(probs)
            for s, p in zip(totals, probs):
                for j, x in enumerate(p):
                    s[j] += x
            i, j = [a.choose() for a in agents]
            if log is None:
                win = main.play(start + k, arms[0][i], arms[1][j])[2]["win"]
            else:
                seed, x, y, win = log[k]
                assert (seed, x, y) == (start + k, i, j)
            agents[0].update(i, win)
            agents[1].update(j, 1 - win)
            records.append([start + k, i, j, win])
    return dict(
        index=index,
        records=records,
        snapshots=snapshots,
        average=[[x / len(records) for x in t] for t in totals],
        final=[a.probabilities() for a in agents],
    )


def assets():
    a = late.assets()
    for p in (
        Path(__file__),
        Path(rule.__file__),
        CONFIG,
        Path("docs/mimic_protocol_v71.md"),
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def execute():
    ROOT.mkdir(exist_ok=False)
    a = assets()
    dump(
        ROOT / "freeze.json",
        dict(assets=a, config=CFG, python=platform.python_version()),
    )
    files = {}
    with ProcessPoolExecutor(8) as pool:
        for section in ("online", "test", "stress"):
            if section == "online":
                batches = ([r] for r in pool.map(train, range(CFG["runs"])))
            else:
                with context():
                    idx = main.seeds(section)
                batches = pool.map(
                    task, [idx[i : i + 8] for i in range(0, len(idx), 8)]
                )
            f = ROOT / (section + ".jsonl.gz")
            with gzip.GzipFile(str(f), "wb", mtime=0) as fp:
                for j, batch in enumerate(batches):
                    for row in batch:
                        fp.write(
                            (json.dumps(row, separators=(",", ":")) + "\n").encode()
                        )
                    if j % 100 == 0:
                        print(section, j, flush=True)
            files[f.name] = digest(f)
            dump(ROOT / "manifest.json", files)
    assert a == assets()


if __name__ == "__main__":
    execute()
