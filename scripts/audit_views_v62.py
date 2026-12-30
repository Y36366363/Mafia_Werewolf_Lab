"""Offline leakage audit. Referee outcomes never appear in model requests."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path

from mafia_lab.engine import Role, Rules, deal
from mafia_lab.simulation import decision_rng
from scripts.run_proposals_v62 import BASE, CFG, FILES, allowed, digest, prompt, select, simulate


def mask_pass(obs):
    """Render the two non-claims alike in a diagnostic copy of the observation."""
    return replace(obs, messages=tuple(replace(m, kind="civilian") if m.kind=="pass" else m
                                       for m in obs.messages))


def pass_targets(obs):
    return sorted({m.speaker for m in obs.messages if m.context == "day"
                   and m.kind=="pass" and m.speaker in allowed(obs)})


def audit():
    result = {}
    for board in CFG["starts"]:
        seed, obs, baseline = select(board)
        outcomes = []
        for t in allowed(obs):
            view, outcome = simulate(board, seed, t)
            if view != obs:
                raise ValueError("prefix mismatch")
            outcomes.append(outcome)
        people = [obs.player,*obs.teammates]
        canonical = mask_pass(obs)
        result[board] = dict(seed=seed, baseline=baseline, choices=outcomes,
                             pass_rule=pass_targets(obs), masked_pass_rule=pass_targets(canonical),
                             original=[prompt(obs,s) for s in people],
                             masked=[prompt(canonical,s) for s in people])
    return result


def check_signal(board, start, n):
    counts = Counter(openings=n)
    rows = []
    rules = Rules(*map(int,board), **BASE["rules"])
    for seed in range(start,start+n):
        obs,base = simulate(board,seed)
        row = dict(seed=seed,baseline=base)
        rows.append(row)
        if obs is None:
            continue
        counts["reached"] += 1
        roles = deal(rules, decision_rng(seed,0,"deal")).roles
        police = {p for p in obs.alive if roles[p]==Role.POLICE}
        passed = set(pass_targets(obs))
        row.update(live_police=sorted(police), passed=sorted(passed))
        counts["pass_available"] += bool(passed)
        counts["pass_seats"] += len(passed)
        counts["police_seats"] += len(police)
        counts["pass_police"] += len(police & passed)
        counts["exact_team"] += passed==police
        counts["masked_pass_seats"] += len(pass_targets(mask_pass(obs)))
    return dict(start=start, rows=rows, **counts)


def report():
    return dict(freeze={str(p):digest(p) for p in FILES+[Path("scripts/audit_views_v62.py")]},
                cases=audit(), audit={b:check_signal(b,start,1024)
                                     for b,start in (("224",267000000),("448",268000000))})


if __name__ == "__main__":
    print(json.dumps(report(),indent=2))
