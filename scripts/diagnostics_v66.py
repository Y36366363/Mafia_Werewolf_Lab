"""Exploratory process counts for the split timing results, separate from confirmatory tests."""

import gzip
import json
from collections import Counter
from pathlib import Path

from scripts.analyze_adaptation_v66 import interaction, paired
from scripts.fit_adaptation_v66 import read
from scripts.run_adaptation_v66 import T, get


def diagnostics():
    rows = read(Path("results/v66"), "test")
    clear = {}
    for dead in [True, False]:
        group = [
            r
            for r in rows
            if not r["info"]["dead"]
            and not r["info"]["hit"]
            and (r["info"]["victim"] == r["info"]["check"]) == dead
        ]
        clear["dead" if dead else "live"] = paired(
            *[[get(r, 10, t, "joint")["win"] for r in group] for t in ["last", "first"]]
        )
    del rows
    with gzip.open("results/v66_confirm/confirm.jsonl.gz") as f:
        rows = [json.loads(line) for line in f]
    out = {}
    contrasts = {}
    for label in ["hit", "clear"]:
        group = [
            r
            for r in rows
            if not r["info"]["dead"] and r["info"]["hit"] == (label == "hit")
        ]
        out[label] = {}
        for t in T:
            c = Counter(n=len(group))
            for r in group:
                i = r["info"]
                roles = i["roles"]
                x = get(r, 10, t, "trail")
                c[
                    "exit_" + (roles[x["exit"]] if x["exit"] is not None else "none")
                ] += 1
                c["checked_exit"] += x["exit"] == i["check"]
                c["public_n2"] += bool(x["hunts"][0][-1])
                c["police_n2"] += roles[x["hunts"][0][2]] == "p"
                c["police_n3"] += len(x["hunts"]) > 1 and roles[x["hunts"][1][2]] == "p"
                c["report_old_check_d2"] += any(
                    d == 2 and target == i["check"]
                    for d, s, p, target, v in x["claims"]
                )
            out[label][t] = dict(c)
        contrasts[label] = paired(
            *[[get(r, 10, t, "trail")["win"] for r in group] for t in ["day2", "last"]]
        )
    return dict(
        original_clear=clear,
        disguised=out,
        wait_minus_last_interaction=interaction(contrasts["hit"], contrasts["clear"]),
    )


if __name__ == "__main__":
    print(json.dumps(diagnostics(), indent=2))
