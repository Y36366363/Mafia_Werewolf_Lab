"""Fresh paired follow-up. Only replace the actual second kill if a PASS is available."""
import json
from pathlib import Path
from scripts.audit_views_v62 import pass_targets
from scripts.run_proposals_v62 import FILES, digest, simulate
from mafia_lab.simulation import decision_rng
from mafia_lab.statistics import paired_summary


def run(board, start, n):
    rows = []
    for seed in range(start, start+n):
        obs, base = simulate(board, seed)
        choices = pass_targets(obs) if obs else []
        if choices:
            target = decision_rng(seed, 1, "kill").choice(choices)
            prefix, response = simulate(board,seed,target)
            if prefix != obs:
                raise ValueError("prefix drift")
        else:
            response = base
        rows.append(dict(seed=seed, choices=choices, base=base, response=response))
    return rows


def summary(rows):
    result = dict(n=len(rows), triggered=sum(bool(r["choices"]) for r in rows))
    for field in ("hit","town_win"):
        a,b = [[int(r[arm][field] or 0) for r in rows] for arm in ("base","response")]
        result[field] = dict(base=sum(a),response=sum(b),paired=paired_summary(a,b))
    return result


if __name__ == "__main__":
    files = FILES + [Path("scripts/audit_views_v62.py"),Path("scripts/pass_response_v62.py")]
    report = dict(freeze={str(p):digest(p) for p in files})
    root = Path("results/v62_views")
    for board, start in (("224",269000000),("448",270000000)):
        rows = run(board,start,1024)
        with (root/(board+".jsonl")).open("x") as stream:
            for r in rows:
                print(json.dumps(r,separators=(",",":")),file=stream)
        report[board] = summary(rows)
    print(json.dumps(report,indent=2))
