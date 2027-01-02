"""Pre-vote exposure bounds and chosen-outcome-only simultaneous learning."""

from pathlib import Path
from collections import Counter
from contextlib import contextmanager
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import json, gzip, platform
from scripts import mimic_v71 as base

ROOT = Path("results/v72")
CONFIG = Path("configs/select_v72.json")
CFG = json.loads(CONFIG.read_text())
main, run, lab = base.main, base.run, base.lab
dump, digest, read = base.dump, base.digest, run.read


def locked(prefix, order, team, old, new):
    tally = Counter(t for _, t in prefix if t is not None)
    rest = set(order[len(prefix) + 1 :])
    for t in order:
        if t not in team and all(
            tally[t] + int(t == v)
            > max(
                tally[q] + int(q == v) + len(rest) - int(q in rest)
                for q in order
                if q != t
            )
            for v in (old, new)
        ):
            return t


def selective(prefix, order, team, old, proposal, center, hit, keep):
    result = dict.fromkeys(("select", "raw", "abstain"), old)
    if not hit or keep or proposal == old:
        return result
    for key, v in [("raw", proposal), ("abstain", None)]:
        if locked(prefix, order, team, old, v) is None:
            continue
        result[key] = v
        threat = int(v is not None and v not in team)
        if (
            result["select"] == old
            and threat + int(v != proposal) < 2
            and threat + int(v != center) <= 1 + int(old != center)
        ):
            result["select"] = v
    return result


class Select(base.Mimic):
    def vote(self, obs, policy_obj, rng, candidates=None):
        n, m = len(self.hidden_votes), len(self.interventions)
        old = lab.Covered.vote(self, obs, policy_obj, rng, candidates)
        if n == len(self.hidden_votes):
            return old
        actor, _, proposal = self.hidden_votes[-1]
        prefix = [
            b for e in obs.public_events if e.kind == "live_vote" for b in e.ballots
        ]
        team = run.teammates(obs)
        order = run.speech_order(obs)
        q = base.call(prefix, self.ev, actor)
        center = proposal if q is None else q
        keep = m != len(self.interventions)
        law = base.rule.civilian(order, actor, center, self.rate / 100)
        u = run.sim.decision_rng(self.seed, 1, "v71_vote", actor).random()
        opts, _ = base.rule.options(prefix, order, team, old, law, u, keep)
        choices = {k: opts[k] for k in ("protect", "safe", "lock")}
        hit = any(c.target == old and c.is_mafia for c in obs.investigations)
        choices.update(selective(prefix, order, team, old, proposal, center, hit, keep))
        self.seen.append(
            dict(
                kind="candidate",
                actor=actor,
                k=len(prefix),
                old=old,
                proposal=proposal,
                center=center,
                hit=hit,
                keep=keep,
                options=choices,
            )
        )
        t = choices[self.style70]
        self.ballots[1, False][actor] = t
        return t

    def choose_kill(self, obs, policy, rng):
        t = super().choose_kill(obs, policy, rng)
        if obs.day == 1 and not self.chases[-1][3]:
            votes = dict(
                next(
                    e.ballots
                    for e in obs.public_events
                    if e.day == 1 and e.kind == "vote"
                )
            )
            pool = set(obs.alive) - run.teammates(obs)
            opts = self.seen[-1]["options"]
            opts["silence"] = min(
                (p for p in pool if votes[p] is None),
                key=lambda p: (p - obs.deaths[0].player) % 16,
                default=opts["joint"],
            )
            t = opts[self.hunt70]
            self.chases[-1][2] = self.nights[-1]["target"] = t
        return t


@contextmanager
def context():
    with (
        base.context(),
        patch.object(main, "CFG", CFG),
        patch.object(main, "Ally", Select),
    ):
        yield


def task(batch):
    with context():
        return [main.one(s) for s in batch]


def gates(x):
    return [
        any(len(set(k["options"].values())) > 1 for k in x["keys"]),
        len(set(x["knives"].values())) > 1,
    ]


def train(job, records=None):
    i, gated = job
    arms = [CFG["pool"], CFG["mafia"]]
    players = [
        base.rule.Learner(len(a), f"v72/{i}/{j}", CFG["eta"], CFG["explore"])
        for j, a in enumerate(arms)
    ]
    start = CFG["online"] + i * CFG["length"]
    total = [[0.0] * len(a) for a in arms]
    log = []
    snapshots = []
    with context():
        for k in range(CFG["length"]):
            probs = [p.probabilities() for p in players]
            if k % CFG["snapshot"] == 0:
                snapshots.append(probs)
            for t, p in zip(total, probs):
                for j, x in enumerate(p):
                    t[j] += x
            a, b = [p.choose() for p in players]
            seed = start + k
            if records is None:
                _, x, g = main.play(seed, arms[0][a], arms[1][b])
                valid = gates(x)
                win = g["win"]
            else:
                s, act, h, valid, win = records[k]
                assert (s, act, h) == (seed, a, b)
            for player, arm, allowed, reward in zip(
                players, (a, b), valid, (win, 1 - win), strict=True
            ):
                if not gated or allowed:
                    player.update(arm, reward)
                else:
                    player.pending = None
            log.append([seed, a, b, valid, win])
    return dict(
        index=i,
        gated=gated,
        records=log,
        snapshots=snapshots,
        average=[[v / len(log) for v in t] for t in total],
        final=[p.probabilities() for p in players],
    )


def assets():
    a = base.assets()
    for f in (Path(__file__), CONFIG, Path("docs/select_protocol_v72.md")):
        a[str(f.resolve().relative_to(Path.cwd()))] = digest(f)
    return a


def execute():
    ROOT.mkdir(exist_ok=False)
    a = assets()
    dump(
        ROOT / "freeze.json",
        dict(config=CFG, assets=a, python=platform.python_version()),
    )
    files = {}
    with ProcessPoolExecutor(8) as pool:
        for section in ("online", "test", "stress"):
            if section == "online":
                jobs = [(i, g) for i in range(CFG["runs"]) for g in (False, True)]
                batches = ([r] for r in pool.map(train, jobs))
            else:
                with context():
                    idx = main.seeds(section)
                batches = pool.map(
                    task, [idx[i : i + 8] for i in range(0, len(idx), 8)]
                )
            f = ROOT / (section + ".jsonl.gz")
            with gzip.GzipFile(str(f), "wb", mtime=0) as fp:
                for j, batch in enumerate(batches):
                    for r in batch:
                        fp.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
                    if j % 100 == 0:
                        print(section, j, flush=True)
            files[f.name] = digest(f)
            dump(ROOT / "manifest.json", files)
    assert a == assets()


if __name__ == "__main__":
    execute()
