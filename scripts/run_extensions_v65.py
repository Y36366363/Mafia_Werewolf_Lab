"""Separate exploratory k=5,6 and fixed-majority night-choice blocks."""

from types import SimpleNamespace
from dataclasses import replace
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch
from concurrent.futures import ProcessPoolExecutor

from mafia_lab import strategies_v16
from mafia_lab.disclosure_v65 import Disclosure
from mafia_lab.mechanisms_v64 import local_view, preference
from mafia_lab.position_table_v65 import seat_scores, weights
from mafia_lab.simulation import decision_rng
from mafia_lab.strategies_v13 import _order_after

from mafia_lab.policies import teammates
from scripts.run_mechanisms_v64 import first_path, exile
from scripts.run_disclosure_v65 import ref, freeze

CONFIG = Path("configs/extensions_v65.json")
SPEC = json.loads(CONFIG.read_text())


def large(k, seed):
    rules = replace(ref.rules("448"), police=k, mafia=k, civilians=2 * k)
    api = Disclosure(ref.CFG, seed, "legacy", "position")
    state = ref.opening(rules, ref.GOOD, ref.MAFIA, seed, api)
    out = ref.continue_game(
        state, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
    )
    roles = "".join(x.value[0] for x in state.roles)
    return dict(
        seed=seed,
        roles=roles,
        win=out.good_win,
        n1=api.nights[0]["target"],
        path=first_path(
            SimpleNamespace(first_obs=api.day_one, ballots=api.ballots), roles
        ),
        ballots=list(api.ballots[1, False].items()),
        exile=exile(api, 1),
        compare=bool(api.comparisons),
    )


def vote_majority(votes):
    return (
        int(sum(votes) * 2 > len(votes)) if sum(votes) * 2 != len(votes) else votes[0]
    )


def proposals(obs, a, seed):
    team = sorted(set(obs.alive) & teammates(obs))
    votes = dict(next(e.ballots for e in obs.public_events if e.kind == "vote"))
    order = sorted(
        obs.alive, key=lambda p: (p - obs.deaths[0].player) % obs.rules.n_players
    )
    pool = [p for p in order if p not in team and p != a and votes[p] in teammates(obs)]
    if len(team) < 2 or not pool:
        return None
    b = pool[0]
    q = SPEC["probability_later"]
    probs = [preference(local_view(obs, p), a, b, q) for p in team]
    gap = [
        abs(_order_after(obs, a).index(p) - _order_after(obs, b).index(p)) for p in team
    ]
    lead = gap.index(max(gap))
    u = [decision_rng(seed, 1, "v65_peer", p).random() for p in team]
    plans = {}
    for tag, draws in [("private", u), ("common", [u[0]] * len(team))]:
        before = [int(t < prob) for prob, t in zip(probs, draws)]
        # Messages carry the intended option and absolute seat movement.
        messages = list(zip(before, gap))
        after = [max(messages, key=lambda m: m[1])[0] for _ in team]
        if tag == "common":
            for p in team:
                view = local_view(obs, p)
                peers = sorted(teammates(view).intersection(view.alive))
                peer = max(
                    peers,
                    key=lambda j: abs(
                        _order_after(view, a).index(j) - _order_after(view, b).index(j)
                    ),
                )
                assert (
                    int(u[0] < preference(local_view(view, peer), a, b, q)) == after[0]
                )
        plans[tag] = dict(
            before=before,
            after=after,
            quiet=vote_majority(before),
            talk=vote_majority(after),
        )
    return dict(a=a, b=b, team=team, leader=lead, gap=gap, probs=probs, plans=plans)


class Night(Disclosure):
    def __init__(self, seed, alternate):
        super().__init__(ref.CFG, seed, "day2", "chase")
        self.options65 = None
        self.use_b = alternate

    def choose_kill(self, obs, policy, rng):
        a = super().choose_kill(obs, policy, rng)
        if obs.day == 1:
            assert self.chases[-1][1] == "position"
            self.options65 = proposals(obs, a, self.seed)
            if self.use_b:
                target = self.options65["b"]
                self.nights[-1]["target"] = target
                self.chases[-1][2] = target
                return target
        return a


def team_game(seed):
    def branch(flag):
        api = Night(seed, flag)
        s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
        o = ref.continue_game(
            s, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
        )
        return o.good_win, api, "".join(r.value[0] for r in s.roles)

    a, g, roles = branch(False)
    b = a
    if g.options65:
        b, h, other = branch(True)
        assert (
            roles == other
            and h.options65 == g.options65
            and h.ballots[1, False] == g.ballots[1, False]
        )
    return dict(seed=seed, roles=roles, options=g.options65, a=a, b=b)


def task(name):
    if name == "team":
        begin, n = SPEC["team"]
        return [team_game(i) for i in range(begin, begin + n)]
    k, begin, n = SPEC["large"][name]
    with patch.object(strategies_v16, "seat_scores", seat_scores):
        weights(k)
        return [large(k, i) for i in range(begin, begin + n)]


def assets():
    source = freeze()
    for file in [
        CONFIG,
        Path(__file__),
        Path("scripts/run_disclosure_v65.py"),
        Path("docs/extensions_protocol_v65.md"),
    ]:
        source[str(file.resolve().relative_to(Path.cwd()))] = ref.digest(file)
    return source


def run(root):
    root.mkdir(exist_ok=False)
    source = assets()
    (root / "freeze.json").write_text(
        json.dumps(dict(config=SPEC, assets=source), indent=2) + "\n"
    )
    names = [*SPEC["large"], "team"]
    manifest = {}
    with ProcessPoolExecutor(3) as pool:
        for name, rows in zip(names, pool.map(task, names)):
            path = root / (name + ".jsonl.gz")
            with gzip.GzipFile(str(path), "wb", mtime=0) as stream:
                for r in rows:
                    stream.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            print(name, len(rows), flush=True)
            manifest[path.name] = ref.digest(path)
    assert source == assets()
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
