"""Inspect overlap of legal opportunity flags and payoff differences on holdouts only."""

from collections import Counter
from statistics import mean, stdev
from scripts import analyze_select_v72 as stats

lab = stats.lab
main = lab.main


def details(rows, population):
    count = Counter()
    example = {}
    for r in rows:
        paths = [stats.branch(r, s) for s in lab.CFG["pool"]]
        pay = [[stats.path(x, h)["win"] for h in lab.CFG["mafia"]] for x in paths]
        police = lab.gates(paths[0])[0]
        can_change = any(len(set(col)) > 1 for col in zip(*pay))
        assert police or not can_change
        count.update(
            deals=1,
            police_active=int(police),
            police_effect=int(can_change),
            unchanged=int(len(set(sum(pay, []))) == 1),
        )
        for x, row in zip(paths, pay):
            active = lab.gates(x)[1]
            different = len(set(row)) > 1
            assert active or not different
            count.update(
                mafia_total=1, mafia_active=int(active), mafia_effect=int(different)
            )
        b = paths[0]
        x = stats.branch(r, "select")
        if x["day"]["votes"] == b["day"]["votes"]:
            continue
        edits = [a for a in x["keys"] if a["options"]["select"] != a["old"]]
        roles = r["info"]["roles"]
        count.update(
            same_exile=int(b["day"]["exile"] == x["day"]["exile"]), acted=len(edits)
        )
        for a in edits:
            t = a["options"]["select"]
            count.update(
                raw=int(t == a["proposal"]),
                pass_vote=int(t is None),
                hit_other=int(t is not None and roles[t] == "m"),
            )
        for h in ("joint", "prefix", "silence", "watch", "recipient"):
            old, new = [p["knives"][h] for p in (b, x)]
            delta = stats.path(x, h)["win"] - stats.path(b, h)["win"]
            if old != new:
                count[h + "_retarget"] += 1
            if delta:
                example.setdefault(
                    h + str(delta),
                    dict(
                        seed=r["seed"],
                        roles=roles,
                        edits=[
                            [
                                a["actor"],
                                a["old"],
                                a["proposal"],
                                a["center"],
                                a["options"]["select"],
                            ]
                            for a in edits
                        ],
                        exile=x["day"]["exile"],
                        before=old,
                        after=new,
                    ),
                )
    variation = {}
    for mode in ("all", "gate"):
        reps = population[mode]["average"]["reps"]
        variation[mode] = dict(
            value_sd=stdev(x["value"] for x in reps),
            gap_sd=stdev(x["gap"] for x in reps),
        )
        for k in ("p", "q"):
            mix = population[mode]["average"]["pooled"][k]
            variation[mode][k + "_mean_tv"] = mean(
                sum(abs(v - w) for v, w in zip(x[k], mix)) / 2 for x in reps
            )
    return dict(counts=dict(count), examples=example, variability=variation)


def summary(results):
    return {
        s: details(lab.read(lab.ROOT, s), results[s]["population"])
        for s in ("test", "stress")
    }


if __name__ == "__main__":
    import json

    lab.dump(
        lab.ROOT / "audit.json",
        summary(json.loads((lab.ROOT / "summary.json").read_text())),
    )
