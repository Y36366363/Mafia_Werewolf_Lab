"""Post hoc accounting by public outcome and actual masked police voter."""

from collections import Counter, defaultdict
from statistics import mean, stdev
from scripts import analyze_mimic_v71 as a

main = a.main


def trace(rows, st, h):
    totals = defaultdict(Counter)
    example = None
    for r in rows:
        before, after = [main.branch(r, k) for k in ("protect", st)]
        d, e = before["day"], after["day"]
        if d["votes"] == e["votes"]:
            continue
        roles = r["info"]["roles"]
        voters = {k["actor"] for k in after["keys"] if k["options"][st] != k["old"]}
        x, y = [u["knives"][h] for u in (before, after)]
        gain = main.path(after, h)["win"] - main.path(before, h)["win"]
        delta = int(roles[y] == "p") - int(roles[x] == "p")
        own = int(y in voters) - int(x in voters)
        partner = any(
            t is not None and roles[t] == "p" and p in voters for p, t in e["votes"]
        )
        same = d["exile"] == e["exile"]
        first = next(k for k in after["keys"] if k["actor"] in voters)
        for key in (
            "all",
            "same" if same else "different",
            "ally" if partner else "outside",
            "was_center" if first["old"] == first["center"] else "off_center",
        ):
            totals[key].update(
                n=1,
                hits=delta,
                self_hit=own,
                other_hit=delta - own,
                win=gain,
                new_hit=int(delta == 1),
                lost_hit=int(delta == -1),
                new_win=int(gain == 1),
                lost_win=int(gain == -1),
            )
        if (
            same
            and not example
            and delta == 1
            and gain == -1
            and len(voters) == 1
            and y in voters
        ):
            example = dict(
                seed=r["seed"],
                voter=y,
                old=first["old"],
                center=first["center"],
                new=first["options"][st],
                knife_before=x,
                exile=e["exile"],
            )
    return dict(example=example, totals=dict(totals))


def uncertainty(rows, play):
    effects = []
    for r in rows:
        with a.exp.context():
            matrix = main.matrix([r])
        effects.append(
            [
                main.rule.values(matrix, x["p"], x["q"])["value"]
                for x in (
                    play["uniform"],
                    play["average"]["pooled"],
                    play["average"]["police_only"],
                    play["average"]["mafia_only"],
                )
            ]
        )
    out = {}
    for i, k in enumerate(("both", "police", "mafia"), 1):
        delta = [v[i] - v[0] for v in effects]
        se = stdev(delta) / len(delta) ** 0.5
        out[k] = dict(
            delta=mean(delta),
            se=se,
            ci95=[mean(delta) - 1.96 * se, mean(delta) + 1.96 * se],
        )
    return out


def summary(results):
    out = {}
    for section in results:
        rows = a.read(a.exp.ROOT, section)
        out[section] = dict(
            uncertainty=uncertainty(rows, results[section]["play"]),
            traces={
                st: {h: trace(rows, st, h) for h in ("joint", "prefix", "trail")}
                for st in a.cfg["police"][1:]
            },
        )
    return out


if __name__ == "__main__":
    import json

    a.exp.dump(
        a.exp.ROOT / "attribution.json",
        summary(json.loads((a.exp.ROOT / "summary.json").read_text())),
    )
