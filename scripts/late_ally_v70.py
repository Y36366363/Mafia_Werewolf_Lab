"""Fresh experiment on partner cover when a known hit would be public."""

from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import gzip, json, platform
from scripts import run_ally_v70 as main

lab, run, rule = main.lab, main.run, main.rule
CONFIG = Path("configs/late_ally_v70.json")
CFG = json.loads(CONFIG.read_text())
ROOT = Path("results/v70_late")


def detect(obs):
    assert obs.role == run.Role.MAFIA and obs.day == 1 and not obs.investigations
    ev = run.evidence(obs)
    targets = set(ev[0].values())
    if len(targets) != 1:
        return
    sole = next(iter(targets))
    team = run.teammates(obs)
    ballot = next(
        e.ballots for e in obs.public_events if e.day == 1 and e.kind == "vote"
    )
    votes = sorted(
        ballot, key=lambda row: (row[0] - obs.deaths[0].player) % obs.rules.n_players
    )
    order = [p for p, t in votes]
    alive = set(obs.alive) - team
    for k, (p, t) in enumerate(votes):
        if p not in alive or t not in alive:
            continue
        pair = run.assess(votes[:k], sole, ev, "guard")
        if not pair or pair[0] not in team:
            continue
        count = Counter(v for _, v in votes[:k] if v is not None)
        suffix = order[k + 1 :]
        if count[t] + 1 + len(suffix) - int(t in suffix) < max(
            count.values(), default=0
        ):
            return p, t


class Late(main.Ally):
    def vote(self, obs, policy_obj, rng, candidates=None):
        n, m = len(self.hidden_votes), len(self.interventions)
        old = lab.Covered.vote(self, obs, policy_obj, rng, candidates)
        if n == len(self.hidden_votes) or m != len(self.interventions):
            return old
        actor, _, proposal = self.hidden_votes[-1]
        team = run.teammates(obs)
        hit = any(c.target == old and c.is_mafia for c in obs.investigations)
        if not hit and proposal not in team:
            return old
        prefix = [
            b for e in obs.public_events if e.kind == "live_vote" for b in e.ballots
        ]
        k = len(prefix)
        order = run.speech_order(obs)
        cert = {
            q: rule.certificates(prefix, order[k + 1 :], order, team, actor, old, q)
            for q in order
            if q in team and q != actor
        }
        safe = [q for q in cert if cert[q]["team"]]
        locked = [q for q in safe if cert[q]["lock"]]

        def choose(pool):
            if not hit or not pool:
                return old
            if proposal in pool:
                return proposal
            return run.sim.decision_rng(self.seed, 1, "ally70_late", actor).choice(pool)

        coin = run.sim.decision_rng(self.seed, 1, "ally70_thin", actor).random() < 0.1
        options = dict(
            protect=old,
            raw=proposal if proposal in safe else old,
            sealed=choose(locked),
            shield=choose(safe),
            noise=choose(safe) if coin else old,
        )
        self.seen.append(
            dict(
                kind="candidate",
                actor=actor,
                old=old,
                proposal=proposal,
                k=k,
                hit=hit,
                coin=coin,
                cert=cert,
                options=options,
            )
        )
        t = options[self.style70]
        self.ballots[1, False][actor] = t
        return t

    def choose_kill(self, obs, policy, rng):
        t = super().choose_kill(obs, policy, rng)
        if obs.day == 1 and not self.chases[-1][3]:
            pair = detect(obs)
            if pair:
                opts = self.seen[-1]["options"]
                opts["watch"], opts["recipient"] = pair
                t = opts[self.hunt70]
                self.chases[-1][2] = t
                self.nights[-1]["target"] = t
        return t


@contextmanager
def context():
    with patch.object(main, "Ally", Late), patch.object(main, "CFG", CFG):
        yield


def task(idx):
    with context():
        return main.task(idx)


def assets():
    a = main.assets()
    for p in (Path(__file__), CONFIG, Path("docs/late_ally_protocol_v70.md")):
        a[str(p.resolve().relative_to(Path.cwd()))] = main.digest(p)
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
        for section in ("train", "test", "stress"):
            with context():
                idx = main.seeds(section)
            f = ROOT / (section + ".jsonl.gz")
            with gzip.GzipFile(str(f), "wb", mtime=0) as fp:
                for j, batch in enumerate(
                    pool.map(task, [idx[i : i + 8] for i in range(0, len(idx), 8)])
                ):
                    for x in batch:
                        fp.write((json.dumps(x, separators=(",", ":")) + "\n").encode())
                    if (j + 1) % 64 == 0:
                        print(section, (j + 1) * 8, flush=True)
            assert a == assets()
            files[f.name] = main.digest(f)
            if section == "train":
                model = ROOT / "learned.json"
                with context():
                    fit = main.fit(run.read(ROOT, section))
                run.sim.dump(model, fit)
                files[model.name] = main.digest(model)
            run.sim.dump(ROOT / "manifest.json", files)


if __name__ == "__main__":
    execute()
