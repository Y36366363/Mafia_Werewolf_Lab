"""Test one conditional private vote after public support on an independent sample."""

from contextlib import contextmanager
import json
from pathlib import Path
import sys
from unittest.mock import patch
from scipy.stats import binomtest
from scripts import coalition_v67 as core
from scripts.analyze_adaptation_v66 import paired
from mafia_lab.engine import Role
from mafia_lab.policies import teammates

SPLITS = {"train": (317000000, 512), "test": (318000000, 1024)}
STYLES = {"base": 0, "crowd": 0, "second": 0}
KEYS = [a + "-" + b for a in core.OPP for b in STYLES]
ORIGINAL = core.assets


def can_add(prefix, team, checked, targets):
    if len(targets) != 1 or checked in targets:
        return False
    votes = [p for p, t in prefix if t == checked]
    return (
        len(votes) == 1
        and votes[0] not in team
        and core.alternative([t for p, t in prefix], next(iter(targets))) is None
    )


class Second(core.Coalition):
    def vote(self, obs, policy, rng, candidates=None):
        old = super().vote(obs, policy, rng, candidates)
        if (
            self.style != "second"
            or candidates is not None
            or obs.role != Role.POLICE
            or obs.day != 1
        ):
            return old
        targets = {
            m.target
            for m in obs.messages
            if m.kind == "report" and m.day == 1 and m.context == "day" and m.verdict
        }
        prefix = [
            pair
            for e in obs.public_events
            if e.kind == "live_vote"
            for pair in e.ballots
        ]
        target = obs.investigations[0].target
        if old != target and can_add(prefix, teammates(obs), target, targets):
            assert obs.investigations[0].is_mafia and not self.designated
            self.designated.append(obs.player)
            self.ballots[1, False][obs.player] = target
            return target
        return old


def assets():
    d = ORIGINAL()
    for p in [Path(__file__), Path("docs/second_vote_protocol_v67.md")]:
        d[str(p.resolve().relative_to(Path.cwd()))] = core.sim.ref.digest(p)
    return d


@contextmanager
def setup():
    with patch.multiple(
        core,
        SPLITS=SPLITS,
        POLICIES=STYLES,
        KEYS=KEYS,
        Coalition=Second,
        assets=assets,
        task=task,
    ):
        yield


def task(job):
    seeds, trees = job
    with (
        setup(),
        patch.object(core.sim.strategies_v16, "seat_scores", core.sim.seat_scores),
    ):
        rows = [core.one(seed, trees) for seed in seeds]
        if trees:
            for r in rows:
                r["transfer"] = {}
                for op in core.OPP:
                    _, g = core.game(r["seed"], op + "-second", trees[op + "-crowd"])
                    assert g["ballots"] == r["data"][op + "-second"]["ballots"]
                    r["transfer"][op] = g
    return rows


def analyze(root):
    with setup():
        out = core.analyze(root)
        rows = core.read(root, "test")
    tests = {}
    for op in core.OPP:

        def paths(style):
            return [r["data"][op + "-" + style] for r in rows]

        second = paths("second")
        transfer = [r["transfer"][op] for r in rows]
        for r, a, b, x in zip(rows, paths("crowd"), second, transfer):
            assert len(b["designated"]) <= 1
            if not b["designated"]:
                assert (
                    a["ballots"] == b["ballots"]
                    and a["win"] == x["win"]
                    and a["hunts"] == x["hunts"]
                )
        results = [g["win"] for g in second]
        for style in ["base", "crowd"]:
            m = paired(results, [g["win"] for g in paths(style)])
            n = m["gain"] + m["loss"]
            m["adjusted"] = min(1.0, 4 * binomtest(m["gain"], n).pvalue) if n else 1.0
            tests[op + "-vs-" + style] = m
        out[op + "-second"].update(
            interventions=sum(bool(g["designated"]) for g in second),
            transfer_wins=sum(g["win"] for g in transfer),
            transfer_hit=sum(
                r["info"]["roles"][g["hunts"][0][2]] == "p"
                for r, g in zip(rows, transfer)
            ),
        )
    return dict(results=out, tests=tests)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "--run":
        with setup():
            core.execute(root)
    else:
        print(json.dumps(analyze(root), indent=2))
