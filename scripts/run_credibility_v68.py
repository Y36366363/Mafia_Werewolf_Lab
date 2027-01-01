"""Paired public ballot protocols and blockwise learning from completed games."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import gzip, json, sys, platform
from mafia_lab.credibility_v68 import (
    assess,
    evidence,
    forecast,
    context,
    minority,
    policy,
)
from mafia_lab.engine import Role, speech_order
from mafia_lab.policies import teammates
from scripts import coalition_v67 as core
from scripts.second_vote_v67 import can_add

sim = core.sim
CONFIG = Path("configs/credibility_v68.json")
CFG = json.loads(CONFIG.read_text())
STYLES = CFG["styles"]
ATTACKS = CFG["attacks"]


class Game(core.run.Partial):
    def __init__(
        self,
        seed,
        style,
        attack,
        learned=None,
        explore=None,
        override=None,
        watch=False,
    ):
        super().__init__(seed, "full", "trail", None)
        self.style, self.attack = style, attack
        self.learned, self.explore, self.override, self.watch = (
            learned,
            explore,
            override,
            watch,
        )
        self.moves = []
        self.interventions = []
        self.forgers = []
        self.seen = []
        self.arm = self.key = None
        self.ev = None
        self.declared = False

    def vote(self, obs, policy_obj, rng, candidates=None):
        before = len(self.hidden_votes)
        old = super().vote(obs, policy_obj, rng, candidates)
        if obs.day != 1 or candidates is not None:
            return old
        ev = evidence(obs)
        self.ev = ev
        reported = set(ev[0].values())
        sole = next(iter(reported)) if len(reported) == 1 else None
        team = teammates(obs)
        p = obs.player
        prefix = [
            pair
            for e in obs.public_events
            if e.kind == "live_vote"
            for pair in e.ballots
        ]
        order = speech_order(obs)
        masked = len(self.hidden_votes) > before
        new = old
        accepted = assess(prefix, sole, ev, self.style)
        if obs.role == Role.MAFIA:
            peers = [q for q in order if q in team]
            slots = {"normal": [], "imitate": peers[:2], "delay": peers[2:]}[
                self.attack
            ]
            if p in slots and sole is not None:
                new = next(q for q in order if q not in team and q != sole)
                self.forgers.append(p)
        elif accepted and accepted[0] != p:
            t = accepted[0]
            if obs.role == Role.CIVILIAN:
                new = t
                draw = sim.decision_rng(self.seed, 1, "v66_civil", p)
                if draw.random() < self.rate / 100:
                    new = draw.choice(sorted(set(obs.alive) - {p, t}))
            elif masked:
                new = t if t not in team else self.hidden_votes[-1][1]
        if masked and self.style in ("second", "pivot"):
            c = obs.investigations[0]
            if (
                c.is_mafia
                and new != c.target
                and can_add(prefix, team, c.target, reported)
            ):
                possible, projected = forecast(
                    prefix, p, new, c.target, list(order)[len(prefix) + 1 :], sole, ev
                )
                if self.style == "second" or possible:
                    assert not self.interventions
                    self.interventions.append(
                        [p, new, c.target, possible, projected, len(prefix)]
                    )
                    new = c.target
        if self.watch and obs.role == Role.CIVILIAN and sole is not None:
            pair = assess(prefix, sole, ev, "crowd")
            if pair and p not in (sole, pair[0]):
                self.seen.append((obs, prefix, sole, pair))
        if self.override and p == self.override[0]:
            assert (
                obs.role == Role.CIVILIAN
                and self.override[1] in obs.alive
                and self.override[1] != p
            )
            new = self.override[1]
        assert new not in team
        if new != old:
            self.moves.append([p, old, new])
        self.ballots[1, False][p] = new
        return new

    def choose_kill(self, obs, policy_obj, rng):
        base = sim.Trial.choose_kill(self, obs, policy_obj, rng)
        if not obs.day:
            return base
        if obs.day == 1:
            self.key = context(obs)
            self.arm = (
                "trail" if self.learned is None else self.learned[self.key]["action"]
            )
            if self.explore is not None:
                draw = sim.decision_rng(self.seed, 1, "v68_explore")
                if self.explore == 0 or draw.random() < CFG["explore"]:
                    self.arm = draw.choice(CFG["arms"])
        if self.chases[-1][3]:
            return base
        t = base
        if self.arm != "chase":
            t = sim.ranked_target(obs, base, self.traces, self.arm == "joint")
            if self.arm == "minority":
                t = minority(obs, t)
        self.chases[-1][1:3] = ["hidden", t]
        self.nights[-1]["target"] = t
        return t


def game(seed, style, attack, learned=None, explore=None, override=None, watch=False):
    a = Game(seed, style, attack, learned, explore, override, watch)
    ref = sim.ref
    s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, a)
    out = ref.continue_game(
        s, ref.GOOD, ref.MAFIA, seed, decision_api=a, public_ballots=True
    )
    roles = "".join(r.value[0] for r in s.roles)
    assert all(roles[t] != "m" and (not pub or t in pub) for _, _, t, pub in a.chases)
    votes = list(a.ballots[1, False].items())
    reported = set(a.ev[0].values())
    sole = next(iter(reported)) if len(reported) == 1 else None
    info = dict(
        roles=roles,
        victim=s.deaths[0].player,
        check=s.investigations[0].target,
        hit=s.investigations[0].is_mafia,
    )
    day = dict(
        votes=votes,
        moves=a.moves,
        forgers=a.forgers,
        report=sole,
        pairs=[
            assess(votes, sole, a.ev, style) for style in ("crowd", "credit", "guard")
        ],
        intervention=a.interventions,
        exile=sim.exile(a, 1),
        context=a.key,
    )
    g = dict(arm=a.arm, win=out.good_win, hunts=a.chases)
    return (info, day, g, a.seen) if watch else (info, day, g)


def one(seed, learned, block=None, full=False):
    if block is not None:
        draw = sim.decision_rng(seed, 0, "v68_assignment")
        st, op = draw.choice(STYLES), draw.choice(ATTACKS)
        info, day, g = game(seed, st, op, learned, block)
        return dict(seed=seed, style=st, attack=op, info=info, day=day, path=g)
    data = {}
    for op in ATTACKS:
        for st in STYLES:
            i, d, g = game(seed, st, op, learned)
            if not data:
                info = i
            assert info == i
            fixed = None
            if full or g["arm"] != "trail":
                j, e, fixed = game(seed, st, op)
                assert i == j and e == d
            data[op + "-" + st] = dict(day=d, history=g, trail=fixed)
    return dict(seed=seed, info=info, data=data)


def seeds(section):
    start, n = CFG[section]
    if section in ("history", "natural"):
        return list(range(start, start + n))
    result = []
    for i in range(start, start + 200000):
        if core.eligible(i):
            result.append(i)
        if len(result) == n:
            return result
    raise RuntimeError(section)


def task(job):
    seedlist, model, block = job
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        return [one(i, model, block) for i in seedlist]


def assets():
    d = core.assets()
    for p in [
        Path(__file__),
        CONFIG,
        Path("docs/credibility_protocol_v68.md"),
        Path("scripts/second_vote_v67.py"),
    ]:
        d[str(p.resolve().relative_to(Path.cwd()))] = sim.ref.digest(p)
    return d


def read(root, section):
    with gzip.open(root / (section + ".jsonl.gz")) as f:
        return [json.loads(l) for l in f]


def feedback(row):
    return row["day"]["context"], row["path"]["arm"], 1 - row["path"]["win"]


def run(root):
    root.mkdir(exist_ok=False, parents=True)
    hashes = assets()
    sim.dump(
        root / "freeze.json",
        dict(assets=hashes, config=CFG, python=platform.python_version()),
    )
    manifest = {}
    log = []
    with ProcessPoolExecutor(6) as pool:
        for section in ("history", "test", "natural"):
            path = root / (section + ".jsonl.gz")
            idx = seeds(section)
            size = CFG["block"] if section == "history" else len(idx)
            with gzip.GzipFile(str(path), "wb", mtime=0, compresslevel=4) as out:
                for first in range(0, len(idx), size):
                    model = policy(log, CFG)
                    jobs = [
                        (idx[i : i + 4], model, first if section == "history" else None)
                        for i in range(first, first + size, 4)
                    ]
                    for j, batch in enumerate(pool.map(task, jobs), 1):
                        for r in batch:
                            out.write(
                                (json.dumps(r, separators=(",", ":")) + "\n").encode()
                            )
                            if section == "history":
                                log.append(feedback(r))
                        if j % 32 == 0:
                            print(section, first + j * 4, flush=True)
            assert assets() == hashes
            manifest[path.name] = sim.ref.digest(path)
            if section == "history":
                sim.dump(root / "learned.json", policy(log, CFG))
                manifest["learned.json"] = sim.ref.digest(root / "learned.json")
            sim.dump(root / "manifest.json", manifest)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
