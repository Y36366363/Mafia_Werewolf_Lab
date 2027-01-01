"""Paired Day 1 simulation, sharing only behaviorally identical branches."""

from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from unittest.mock import patch
import gzip, json, platform
from mafia_lab import ally_v70 as rule
from scripts import second_hunt_v69 as counter

lab = counter.lab
run = lab.run
ROOT = Path("results/v70")
CONFIG = Path("configs/ally_v70.json")
CFG = json.loads(CONFIG.read_text())
digest = lab.digest
MODEL = {k: dict(action="joint") for k in lab.MODEL}


class Ally(lab.Covered):
    def __init__(self, *args, style70, hunt70, **kw):
        super().__init__(*args, **kw)
        self.style70 = style70
        self.hunt70 = hunt70

    def vote(self, obs, policy_obj, rng, candidates=None):
        n, m, nmoves = len(self.hidden_votes), len(self.interventions), len(self.moves)
        old = super().vote(obs, policy_obj, rng, candidates)
        if n == len(self.hidden_votes) or m != len(self.interventions):
            return old
        actor, _, proposal = self.hidden_votes[-1]
        team = run.teammates(obs)
        prefix = [
            pair
            for e in obs.public_events
            if e.kind == "live_vote"
            for pair in e.ballots
        ]
        reports = set(self.ev[0].values())
        sole = next(iter(reports)) if len(reports) == 1 else None
        accepted = run.assess(prefix, sole, self.ev, "guard")
        partner = accepted[0] if accepted and accepted[0] != actor else proposal
        if partner not in team or partner == actor:
            return old
        order = run.speech_order(obs)
        k = len(prefix)
        cert = rule.certificates(
            prefix, order[k + 1 :], order, team, actor, old, partner
        )
        fallback = run.sim.decision_rng(self.seed, 1, "ally70", actor).choice(
            sorted(set(obs.alive) - team)
        )
        options = dict(
            protect=old,
            lock=partner if cert["lock"] else old,
            team=partner if cert["team"] else old,
            target=partner if cert["target"] else old,
            reserve=partner if cert["team"] else fallback,
        )
        t = options[self.style70]
        self.seen.append(
            dict(
                kind="candidate",
                k=k,
                actor=actor,
                proposal=proposal,
                partner=partner,
                old=old,
                options=options,
                **cert,
            )
        )
        if t != old:
            if len(self.moves) > nmoves:
                self.moves.pop()
            self.ballots[1, False][actor] = t
        return t

    def choose_kill(self, obs, policy, rng):
        base = super().choose_kill(obs, policy, rng)
        if obs.day != 1:
            return base
        options = dict.fromkeys(CFG["mafia"], base)
        if not self.chases[-1][3]:
            candidate = counter.recognize(obs, self.traces)
            if candidate is not None:
                options["second"] = candidate
            options["late"] = lab.cover.latest(obs, base, self.traces, True)
            # Original position fallback matters if only mismatch points exist.
            # Reuse the saved underlying position choice from the parent.
            options["trail"] = run.sim.ranked_target(
                obs, self.position70, self.traces, False
            )
        self.seen.append(dict(kind="knives", options=options))
        t = options[self.hunt70]
        self.chases[-1][2] = t
        self.nights[-1]["target"] = t
        return t


def play(seed, st, h):
    original = run.sim.Trial.choose_kill

    def track(self, obs, *args):
        t = original(self, obs, *args)
        if obs.day == 1:
            self.position70 = t
        return t

    with (
        patch.object(run, "Game", partial(Ally, style70=st, hunt70=h)),
        patch.object(run.sim.Trial, "choose_kill", track),
    ):
        i, d, g, events = run.game(seed, "relative", "normal", MODEL, watch=True)
    keys = [x for x in events if isinstance(x, dict) and x.get("kind") == "candidate"]
    knives = events[-1]["options"]
    assert g["hunts"][0][2] == knives[h]
    d.pop("moves")
    return i, dict(day=d, keys=keys, knives=knives), g


def one(seed):
    paths = {}
    aliases = {}
    for st in CFG["police"]:
        other = next(
            (
                s
                for s, x in paths.items()
                if all(k["options"][st] == k["options"][s] for k in x["keys"])
            ),
            None,
        )
        if other:
            aliases[st] = other
            continue
        i, x, g = play(seed, st, "joint")
        if not paths:
            info = i
        assert info == i
        choices = {str(x["knives"]["joint"]): g}
        for h, num in x["knives"].items():
            if str(num) not in choices:
                j, y, result = play(seed, st, h)
                assert i == j and x == y
                choices[str(num)] = result
        paths[st] = dict(**x, paths=choices)
    return dict(seed=seed, info=info, paths=paths, aliases=aliases)


def branch(r, st):
    return r["paths"][r["aliases"].get(st, st)]


def path(x, h):
    return x["paths"][str(x["knives"][h])]


def matrix(rows):
    return [
        [
            sum(path(branch(r, st), h)["win"] for r in rows) / len(rows)
            for h in CFG["mafia"]
        ]
        for st in CFG["pool"]
    ]


def fit(rows):
    n = CFG["batch"]
    return rule.train([matrix(rows[i : i + n]) for i in range(0, len(rows), n)], CFG)


def task(idx):
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        return [one(s) for s in idx]


def seeds(section):
    start, n = CFG[section]
    if section != "stress":
        return list(range(start, start + n))
    with patch.object(lab.exp, "START", start), patch.object(lab.exp, "N", n):
        return [s for s, r in lab.exp.seeds() if r == "p"]


def assets():
    a = lab.assets()
    for p in (
        Path(counter.__file__),
        Path(rule.__file__),
        Path(__file__),
        CONFIG,
        Path("docs/ally_protocol_v70.md"),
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
        for section in ("train", "test", "stress"):
            idx = seeds(section)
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
            files[f.name] = digest(f)
            if section == "train":
                model = ROOT / "learned.json"
                run.sim.dump(model, fit(run.read(ROOT, section)))
                files[model.name] = digest(model)
            run.sim.dump(ROOT / "manifest.json", files)


if __name__ == "__main__":
    execute()
