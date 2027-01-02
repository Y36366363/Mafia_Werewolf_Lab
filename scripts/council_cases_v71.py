"""Freeze paired Night 2 actions and public three-mafia views before model use."""

from pathlib import Path
from dataclasses import asdict
from unittest.mock import patch
import json
from scripts import run_cover_v69 as lab

run = lab.run
ROOT = Path("results/v71_cases")
START = 344000000
digest = lab.digest


class Observe(lab.Covered):
    def choose_kill(self, obs, policy, rng):
        t = super().choose_kill(obs, policy, rng)
        if obs.day != 1 or self.chases[-1][3]:
            return t
        team = run.teammates(obs)
        voters = sorted(team & set(obs.alive))
        if len(voters) != 3:
            return t
        assert obs.role == run.Role.MAFIA and not obs.investigations
        order = sorted(
            set(obs.alive) - team, key=lambda q: (q - obs.deaths[0].player) % 16
        )
        alt = next(q for q in [self.position, *order] if q != t)
        assert {t, alt} <= set(order)
        public = dict(
            mafia=sorted(team),
            alive=list(obs.alive),
            speech=[asdict(m) for m in obs.messages],
            votes=[
                [list(b) for b in e.ballots]
                for e in obs.public_events
                if e.kind in ("vote", "pk_vote")
            ],
        )
        self.seen.append((public, voters, [t, alt]))
        if self.flip:
            t = alt
            self.chases[-1][2] = self.nights[-1]["target"] = t
        return t


def probe(seed):
    original = run.sim.Trial.choose_kill

    def track(self, obs, *args):
        t = original(self, obs, *args)
        if obs.day == 1:
            self.position = t
        return t

    paths = []
    with patch.object(run.sim.Trial, "choose_kill", track):
        for flip in (False, True):
            a = Observe(
                seed, "relative", "normal", {k: dict(action="joint") for k in lab.MODEL}
            )
            a.flip = flip
            ref = run.sim.ref
            s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, a)
            # Run to the terminal even if the council is ineligible.
            out = ref.continue_game(
                s, ref.GOOD, ref.MAFIA, seed, decision_api=a, public_ballots=True
            )
            if not a.seen or not isinstance(a.seen[-1], tuple):
                assert not flip
                return None
            if not flip:
                public, voters, options = a.seen[-1]
            assert (public, voters, options) == a.seen[-1]
            t = options[int(flip)]
            assert a.chases[0][2] == t
            paths.append(
                dict(
                    target=t, police=s.roles[t] == run.Role.POLICE, win=1 - out.good_win
                )
            )
    return dict(seed=seed, public=public, voters=voters, paths=paths)


def generate():
    records = []
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for s in range(START, START + 12000):
            c = probe(s)
            if c is None:
                continue
            records.append(c)
            if len(select(records)) == 8:
                return records
    raise ValueError("not enough cases")


def select(records):
    return [c for c in records if c["paths"][0]["win"] != c["paths"][1]["win"]]


def assets():
    a = lab.assets()
    for p in (Path(__file__), Path("docs/council_protocol_v71.md")):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=False)
    a = assets()
    run.sim.dump(ROOT / "freeze.json", dict(start=START, assets=a))
    records = generate()
    assert a == assets()
    f = ROOT / "pairs.json"
    run.sim.dump(f, records)
    run.sim.dump(ROOT / "manifest.json", {f.name: digest(f)})
    print(len(records), [x["seed"] for x in select(records)])
