"""Paired 448 experiments. Train and pin opponent choices before the test run."""

import gzip
import json
import platform
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

from mafia_lab import strategies_v16
from mafia_lab.engine import Role
from mafia_lab.policies import teammates
from mafia_lab.position_table_v65 import seat_scores
from mafia_lab.simulation import decision_rng
from scripts.continuation_v65 import Follow, assets, ref, exile
from scripts.run_extensions_v65 import proposals, vote_majority

CONFIG = Path("configs/adaptation_v66.json")
CFG = json.loads(CONFIG.read_text())
T = CFG["timings"]
H = CFG["hunters"]


def ranked_target(obs, base, flags, joint):
    if obs.role != Role.MAFIA or obs.investigations or obs.day < 1:
        raise ValueError("night mafia view required")
    allies = teammates(obs)
    pool = set(obs.alive) - allies
    assert base in pool
    counts = Counter(
        p
        for e in obs.public_events
        if e.kind == "vote"
        for p, t in e.ballots
        if p in pool and t in allies
    )
    if joint:
        for p, bits in flags.items():
            if p in pool:
                counts[p] += sum(bits)
    if not counts or max(counts.values()) == 0:
        return base
    start = obs.deaths[0].player
    return min(pool, key=lambda p: (-counts[p], (p - start) % obs.rules.n_players))


class Trial(Follow):
    def __init__(self, seed, timing, rate, hunter, team=False):
        if timing not in T or hunter not in H or not 0 <= rate <= 100:
            raise ValueError("invalid v66 policy")
        super().__init__(seed, "read" if hunter == "read" else "chase", timing, True)
        self.rate = rate
        self.strategy = hunter
        self.edits = []
        self.team = team
        self.options = None
        self.civil_votes = 0

    def vote(self, obs, policy, rng, candidates=None):
        target = super().vote(obs, policy, rng, candidates)
        if obs.role == Role.CIVILIAN and candidates is None:
            self.civil_votes += 1
            draw = decision_rng(self.seed, obs.day, "v66_civil", obs.player)
            if draw.random() < self.rate / 100:
                pool = sorted(set(obs.alive) - {obs.player, target})
                if pool:
                    change = draw.choice(pool)
                    self.edits.append([obs.day, obs.player, target, change])
                    self.ballots[obs.day, False][obs.player] = target = change
        return target

    def choose_kill(self, obs, policy, rng):
        base = super().choose_kill(obs, policy, rng)
        if obs.day == 0 or self.chases[-1][3]:
            return base
        target = base
        if self.team:
            if obs.day == 1:
                self.options = proposals(obs, base, self.seed)
                if self.team == "b" and self.options:
                    target = self.options["b"]
        elif self.strategy in ("trail", "joint"):
            target = ranked_target(obs, base, self.traces, self.strategy == "joint")
        if target != base:
            self.nights[-1]["target"] = target
            self.chases[-1][1:3] = [
                "b" if self.team else (self.strategy if self.traces else "trail"),
                target,
            ]
        return target


def play(seed, timing, rate, hunter, team=False):
    api = Trial(seed, timing, rate, hunter, team)
    state = ref.opening(ref.rules(CFG["board"]), ref.GOOD, ref.MAFIA, seed, api)
    out = ref.continue_game(
        state, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
    )
    roles = "".join(r.value[0] for r in state.roles)
    for d, how, p, public in api.chases:
        assert roles[p] != "m" and (not public or (p in public and how == "public"))
    for m in api.audit_reports:
        assert roles[m.speaker] == "m" or (
            roles[m.speaker] == "p" and m.verdict == (roles[m.target] == "m")
        )
    check = state.investigations[0]
    assert api.first_info["hit"] == check.is_mafia
    info = dict(
        roles=roles,
        dead=api.first_info["dead_team"],
        hit=check.is_mafia,
        victim=state.deaths[0].player,
        check=check.target,
        prior=api.first_info["prior"],
    )
    row = dict(
        win=out.good_win,
        claims=api.claims,
        hunts=api.chases,
        flags=api.traces,
        edits=api.edits,
        votes=api.civil_votes,
        exit=exile(api, 1),
        d1=list(api.ballots[1, False].values()),
        stopped=api.suppressed,
    )
    return info, row, api.options


def one(seed, full=False):
    data = {}
    info = None
    for rate in CFG["noise_percent"]:
        block = {}
        for t in T:
            if block and info["dead"] and not full:
                continue
            paths = {}
            for h in H:
                if (
                    not full
                    and not paths.get("chase", {}).get("flags")
                    and h in ("read", "joint")
                ):
                    continue
                x, g, _ = play(seed, t, rate, h)
                assert not info or x == info
                info = x
                paths[h] = g
            block[t] = paths
        data[str(rate)] = block
    return dict(seed=seed, info=info, data=data)


def get(row, rate, t, h):
    block = row["data"][str(rate)]
    paths = block[t] if t in block else block[T[0]]
    if h in paths:
        return paths[h]
    assert not paths["chase"]["flags"]
    return paths[{"read": "chase", "joint": "trail"}[h]]


def team_row(seed):
    rate = CFG["primary_noise"]
    info, a, p = play(seed, "day2", rate, "chase", "a")
    b = a
    if p:
        check, b, other = play(seed, "day2", rate, "chase", "b")
        assert info == check and p == other and a["d1"] == b["d1"]
        for tag, v in p["plans"].items():
            # Self and peer predictions are made with the forecaster's own draw.
            u = [
                decision_rng(seed, 1, "v65_peer", actor).random() for actor in p["team"]
            ]
            if tag == "common":
                u = [u[0]] * len(u)
            v["forecast"] = [[int(z < q) for q in p["probs"]] for z in u]
            assert [line[i] for i, line in enumerate(v["forecast"])] == v["before"]
            v["partial"] = [
                (
                    end
                    if decision_rng(seed, 1, "v66_adopt", actor).random()
                    < CFG["adoption"]
                    else start
                )
                for actor, start, end in zip(p["team"], v["before"], v["after"])
            ]
            v["partial_b"] = vote_majority(v["partial"])
    return dict(seed=seed, info=info, a=a, b=b, options=p)


def frozen():
    hashes = assets()
    for f in [
        Path(__file__),
        CONFIG,
        Path("docs/adaptation_protocol_v66.md"),
        Path("scripts/run_extensions_v65.py"),
        Path("configs/extensions_v65.json"),
        Path("scripts/fit_adaptation_v66.py"),
    ]:
        hashes[str(f.resolve().relative_to(Path.cwd()))] = ref.digest(f)
    return hashes


def dump(path, d):
    path.write_text(json.dumps(d, indent=2) + "\n")


def task(job):
    section, start = job
    with patch.object(strategies_v16, "seat_scores", seat_scores):
        return [
            team_row(i) if section == "team" else one(i)
            for i in range(start, start + 8)
        ]


def run(root, jobs):
    from scripts.fit_adaptation_v66 import fit

    root.mkdir(exist_ok=False, parents=True)
    hashes = frozen()
    dump(
        root / "freeze.json",
        dict(python=platform.python_version(), config=CFG, assets=hashes),
    )
    manifest = {}
    with ProcessPoolExecutor(jobs) as pool:
        for section in ("fit", "test", "team"):
            first, n = CFG[section]
            assert n % 8 == 0
            path = root / (section + ".jsonl.gz")
            with gzip.GzipFile(str(path), "wb", compresslevel=4, mtime=0) as out:
                tasks = [(section, i) for i in range(first, first + n, 8)]
                for j, rows in enumerate(pool.map(task, tasks), 1):
                    for r in rows:
                        out.write(
                            (json.dumps(r, separators=(",", ":")) + "\n").encode()
                        )
                    if not j % 16:
                        print(section, j * 8, flush=True)
            assert frozen() == hashes
            manifest[path.name] = ref.digest(path)
            if section == "fit":
                fp = root / "selection.json"
                dump(fp, fit(root))
                manifest[fp.name] = ref.digest(fp)
            dump(root / "manifest.json", manifest)


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 6)
