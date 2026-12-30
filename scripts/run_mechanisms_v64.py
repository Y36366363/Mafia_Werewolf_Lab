"""Run paired v64 games with frozen source and explicit reuse of identical paths."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import platform

from mafia_lab.engine import Role, speech_order
from mafia_lab.mechanisms_v64 import Mechanisms, day_reports
from scripts import run_coordination_v63 as ref

CONFIG = Path("configs/mechanisms_v64.json")
CFG = json.loads(CONFIG.read_text())


def first_path(api, roles):
    obs = api.first_obs
    if obs is None:
        return None
    reps = day_reports(obs)
    if len(reps) != 2 or len({(m.target, m.verdict) for m in reps.values()}) != 2:
        return None
    order = speech_order(obs)

    def tag(m):
        p, t = m.speaker, m.target
        if not m.verdict:
            return "clear"
        if t in reps:
            return "rival"
        if t not in order:
            return "dead"
        if order.index(t) < order.index(p):
            return "early"
        if not any(
            q.kind == "nominate"
            and q.context == "day"
            and q.speaker == t
            and q.target == p
            for q in obs.messages
        ):
            return "silent_" + roles[t]
        return "match" if api.ballots[1, False][t] == p else "miss_" + roles[t]

    assert {roles[p] for p in reps} == {"p", "m"}
    return {roles[p]: [tag(m), p, m.target] for p, m in reps.items()}


def exile(api, day):
    votes = api.ballots.get((day, True), api.ballots.get((day, False), {}))
    top = Counter(t for t in votes.values() if t is not None).most_common(2)
    return top[0][0] if top and (len(top) == 1 or top[0][1] != top[1][1]) else None


def game(board, seed, trace=False, **kw):
    api = Mechanisms(ref.CFG, CFG, seed, **kw)
    state = ref.opening(ref.rules(board), ref.GOOD, ref.MAFIA, seed, api)
    out = ref.continue_game(
        state,
        ref.GOOD,
        ref.MAFIA,
        seed,
        decision_api=api,
        public_ballots=True,
        reveal_roles=api.disclosure != "none",
        trace=trace,
    )
    roles = "".join(r.value[0] for r in state.roles)
    for m in api.audit_reports:
        assert roles[m.speaker] != "c"
        assert roles[m.speaker] != "p" or m.verdict == (roles[m.target] == "m")
    for r in api.responses:
        if api.op == "combined" or r["actor"] in api.forced:
            assert r["nominated"] and r["source"] == r["target"]
    path = first_path(api, roles)
    single = None
    if api.comparisons:
        assert path and api.pair
        singles = {r["supported"] for r in api.comparisons}
        assert len(singles) == 1
        single = singles.pop()
        assert (single is not None) == (
            sum(t[0] == "match" for t in path.values()) == 1
        )
        if single is not None:
            assert path[roles[single]][0] != "match"
    if trace:
        return out, api, state
    return dict(
        win=out.good_win,
        roles=roles,
        n1=api.nights[0]["target"],
        n2=api.nights[1]["target"] if len(api.nights) > 1 else None,
        path=path,
        enter=bool(api.entering_pair),
        pair=bool(api.pair),
        compare=api.compare_votes,
        single=single,
        draws=api.draws,
        counters=len(api.responses),
        forced=api.forced,
        exiles=[exile(api, d) for d in (1, 2)],
        votes=[list(api.ballots.get((d, False), {}).items()) for d in (1, 2)],
        pool=api.vote_pool,
        changes=api.replacements,
        v=api.changed_vote,
        k=api.changed_kill,
        plans=api.plans,
    )


def one(board, seed, full=False):
    data, alias = {}, {}

    def arm(key, same=None, **kw):
        if same and not full:
            alias[key] = alias.get(same, same)
            return data[alias[key]]
        data[key] = game(board, seed, **kw)
        return data[key]

    for night in CFG["nights"]:
        main = night + "-combined-M2"
        for op in CFG["opponents"]:
            prefix = night + "-" + op + "-"
            key = prefix + "M2"
            same = main if op != "combined" and not data[main]["counters"] else None
            h = arm(key, same, night=night, op=op)
            for rec in CFG["receivers"][1:]:
                changed = h["single"] is not None or (rec == "N" and h["draws"])
                arm(
                    prefix + rec,
                    None if changed else key,
                    night=night,
                    op=op,
                    receiver=rec,
                )
        for rev in CFG["disclosures"]:
            arm(night + "-" + rev, night=night, disclosure=rev)
    for start in CFG["openings"]:
        arm("start-" + start, start=start)
    base = data["position-combined-M2"]
    plans = base["plans"]
    if plans:
        alt = arm("alternate", alternate=True)
        assert alt["n2"] == plans["b"] and alt["plans"] == plans
    for name in CFG["team"]:
        alias["team-" + name] = (
            "alternate" if plans and plans["choices"][name] else "position-combined-M2"
        )
    roles = base["roles"]
    for g in data.values():
        assert g.pop("roles") == roles
        g.pop("plans")
    return dict(seed=seed, roles=roles, plans=plans, data=data, alias=alias)


def freeze():
    assets = ref.freeze()
    for p in [
        CONFIG,
        ref.CONFIG,
        Path(ref.__file__),
        Path(__file__),
        Path("docs/mechanisms_protocol_v64.md"),
    ]:
        assets[str(p.resolve().relative_to(Path.cwd()))] = ref.digest(p)
    return assets


def batch(args):
    b, start = args
    return [one(b, i) for i in range(start, start + 16)]


def run(root, jobs):
    root.mkdir(exist_ok=False, parents=True)
    assets = freeze()
    (root / "freeze.json").write_text(
        json.dumps(
            dict(python=platform.python_version(), assets=assets, config=CFG), indent=2
        )
        + "\n"
    )
    manifest = {}
    assert CFG["n"] % 16 == 0
    with ProcessPoolExecutor(jobs) as pool:
        for board in reversed(CFG["boards"]):
            path = root / (board + ".jsonl.gz")
            tasks = [(board, CFG["boards"][board] + i) for i in range(0, CFG["n"], 16)]
            with gzip.GzipFile(str(path), "wb", compresslevel=5, mtime=0) as stream:
                for i, rows in enumerate(pool.map(batch, tasks)):
                    for row in rows:
                        stream.write(
                            (json.dumps(row, separators=(",", ":")) + "\n").encode()
                        )
                    if (i + 1) % 16 == 0:
                        print(board, (i + 1) * 16, flush=True)
            manifest[path.name] = ref.digest(path)
    assert freeze() == assets
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=6)
    args = p.parse_args()
    run(args.output, args.jobs)
