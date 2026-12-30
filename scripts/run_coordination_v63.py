"""Frozen matched games. Run from root via python -m scripts.run_coordination_v63."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys

from mafia_lab.coordination_v61 import Decisions
from mafia_lab.coordination_v63 import Study, cover, pass_pool
from mafia_lab.engine import Rules, Role
from mafia_lab.policies import GoodPolicy, MafiaPolicy
from mafia_lab.simulation import opening, continue_game
from mafia_lab.strategies_v31 import GoodPolicyV31, MafiaPolicyV31

CONFIG = Path("configs/coordination_v63.json")
CFG = json.loads(CONFIG.read_text())
BASIC = json.loads(Path("configs/coordination_v61.json").read_text())
GOOD, MAFIA = GoodPolicyV31(**CFG["good"]), MafiaPolicyV31(**CFG["mafia"])


def rules(board):
    p, m, c = map(int, board)
    return replace(Rules(**CFG["rules"]), police=p, mafia=m, civilians=c)


class Basic(Decisions):
    def __init__(self, seed, legacy, attack):
        super().__init__("independent", seed)
        self.legacy, self.attack = legacy, attack
        self.options = []
        self.second = None

    def message(self, obs, policy, rng, context="day", override=None):
        msg = super().message(obs, policy, rng, context, override)
        return cover(msg, self.seed, None if self.legacy else CFG["cover_probability"])

    def choose_kill(self, obs, policy, rng):
        if obs.day != 1:
            return super().choose_kill(obs, policy, rng)
        self.options = pass_pool(obs)
        self.second = (
            rng.choice(self.options)
            if self.options and self.attack
            else super().choose_kill(obs, policy, rng)
        )
        return self.second


def basic(board, seed, legacy, attack):
    api = Basic(seed, legacy, attack)
    good, mafia = GoodPolicy(**BASIC["good"]), MafiaPolicy(**BASIC["mafia"])
    state = opening(rules(board), good, mafia, seed, api)
    out = continue_game(state, good, mafia, seed, decision_api=api, public_ballots=True)
    return dict(win=out.good_win, n2=api.second, options=api.options)


def run_game(
    board, seed, night, opponent, receiver="M2", *, reveal=False, trace=False, **kw
):
    api = Study(CFG, seed, night, opponent, receiver, **kw)
    state = opening(rules(board), GOOD, MAFIA, seed, api)
    out = continue_game(
        state,
        GOOD,
        MAFIA,
        seed,
        decision_api=api,
        public_ballots=True,
        reveal_roles=reveal,
        trace=trace,
    )
    for m in api.audit_reports:
        role = state.roles[m.speaker]
        assert role != Role.CIVILIAN
        if role == Role.POLICE:
            assert m.verdict == (state.roles[m.target] == Role.MAFIA)
    assert len(api.responses) == len(api.counter_plans)
    for r in api.responses:
        assert not api.force_ballot or r["source"] == r["target"]
        assert not api.force_nomination or r["nominated"]
        assert api.ballots[1, False][r["actor"]] == r["target"]
    if api.pair:
        assert {state.roles[p] for p in api.pair} == {Role.MAFIA, Role.POLICE}
    if trace:
        return out, api, state
    first_two = [list(api.ballots.get((day, False), {}).items()) for day in (1, 2)]
    exiles = []
    for d in (1, 2):
        votes = api.ballots.get((d, True), api.ballots.get((d, False), {}))

        top = Counter(v for v in votes.values() if v is not None).most_common(2)
        exiles.append(
            top[0][0] if top and (len(top) == 1 or top[0][1] > top[1][1]) else None
        )
    actual_draws = [(d, pk, p, api.ballots[d, pk][p]) for d, pk, p in api.team_draws]
    return dict(
        win=out.good_win,
        n2=api.nights[1]["target"] if len(api.nights) > 1 else None,
        options=api.options,
        enter=bool(api.entering_pair),
        pair=bool(api.pair),
        compare=len(api.comparisons),
        single=sum(r["supported"] is not None for r in api.comparisons),
        double=sum(bool(r.get("double")) for r in api.comparisons),
        draws=api.draws,
        team=actual_draws,
        redirect=api.changed_vote,
        retarget=api.changed_kill,
        counter=len(api.responses),
        ballots=first_two,
        exiles=exiles,
        pk=[(d, True) in api.ballots for d in (1, 2)],
        roles="".join(r.value[0] for r in state.roles),
        labels=[(p, k) for p, k in api.speech if k in {"pass", "civilian"}],
    )


def one(board, seed, full=False):
    data, alias = {}, {}

    def arm(key, night, op, receiver="M2", same=None, **kw):
        if same and not full:
            alias[key] = alias.get(same, same)
            return data[alias[key]]
        data[key] = run_game(board, seed, night, op, receiver, **kw)
        return data[key]

    for night in CFG["night"]:
        for op in CFG["opponents"]:
            prefix = night + "_" + op + "_"
            # If no mafia could respond on the original path, neither forced
            # imitation can be the first change under this receiver.
            reuse = op != "original" and not data[night + "_original_M2"]["counter"]
            key = prefix + "M2"
            h = arm(key, night, op, same=night + "_original_M2" if reuse else None)
            arm(
                prefix + "N",
                night,
                op,
                "N",
                same=key if not h["draws"] and not h["single"] else None,
            )
            arm(prefix + "M0", night, op, "M0", same=key if not h["draws"] else None)
            if op == "ballot":
                continue
            rkey = prefix + "R"
            r = arm(
                rkey,
                night,
                op,
                reveal=True,
                same=night + "_original_R" if reuse else None,
            )
            for base, name, game, flip in [(key, "C", h, False), (rkey, "RC", r, True)]:
                arm(
                    prefix + name,
                    night,
                    op,
                    reveal=flip,
                    shared=True,
                    same=base if len(game["draws"]) < 2 else None,
                )
                if op == "combined":
                    for mode in ("I", "S"):
                        arm(
                            prefix + ("R" if flip else "") + mode,
                            night,
                            op,
                            reveal=flip,
                            mafia_draw=mode,
                            same=base if not game["team"] else None,
                        )
            if op == "combined" and night == "position":
                for legacy in (False, True):
                    arm(
                        prefix + ("old_attack" if legacy else "attack"),
                        night,
                        op,
                        legacy=legacy,
                        attack=True,
                    )
                    if legacy:
                        old = arm(prefix + "old", night, op, legacy=True)
                        assert all(
                            old[k] == h[k] for k in h if k not in {"options", "labels"}
                        )
    basic_rows = {
        k: basic(board, seed, legacy, attack)
        for k, legacy, attack in (
            ("old", True, False),
            ("old_attack", True, True),
            ("mix", False, False),
            ("attack", False, True),
        )
    }
    assert all(basic_rows["old"][k] == basic_rows["mix"][k] for k in ("win", "n2"))
    assert len({r["roles"] for r in data.values()}) == 1
    roles = next(iter(data.values()))["roles"]
    for r in data.values():
        del r["roles"]
    return dict(seed=seed, roles=roles, basic=basic_rows, data=data, alias=alias)


def batch(args):
    board, start, n = args
    return [one(board, seed) for seed in range(start, start + n)]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    paths = {
        CONFIG,
        Path("configs/coordination_v61.json"),
        Path(__file__),
        Path("docs/coordination_protocol_v63.md"),
    }
    for name, mod in sys.modules.items():
        if name == "mafia_lab" or name.startswith("mafia_lab."):
            paths.add(Path(mod.__file__))
    return {str(p.resolve().relative_to(Path.cwd())): digest(p) for p in sorted(paths)}


def main(output, jobs):
    output.mkdir(exist_ok=False, parents=True)
    frozen = freeze()
    (output / "freeze.json").write_text(
        json.dumps(
            dict(config=CFG, python=platform.python_version(), assets=frozen), indent=2
        )
        + "\n"
    )
    manifest = {}
    with ProcessPoolExecutor(jobs) as pool:
        for board in ("448", "336", "224"):
            start = CFG["boards"][board]
            tasks = [
                (board, start + i, min(16, CFG["n"] - i))
                for i in range(0, CFG["n"], 16)
            ]
            path = output / (board + ".jsonl.gz")
            with gzip.GzipFile(str(path), "wb", compresslevel=5, mtime=0) as stream:
                for j, rows in enumerate(pool.map(batch, tasks)):
                    for row in rows:
                        stream.write(
                            (json.dumps(row, separators=(",", ":")) + "\n").encode()
                        )
                    if (j + 1) % 16 == 0:
                        print(board, (j + 1) * 16, flush=True)
            manifest[path.name] = digest(path)
    if freeze() != frozen:
        raise ValueError("Source drift")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    main(args.output, args.jobs)
