"""Paired comparisons on untouched repair holdouts."""

from scripts import repair_v71 as test, analyze_mimic_v71 as stats

exp = test.exp
main = exp.main


def evaluate(rows):
    def series(st, h):
        for r in rows:
            b = main.branch(r, st)
            yield int(r["info"]["roles"][b["knives"][h]] == "p"), main.path(b, h)["win"]

    result = {}
    for st in test.CFG["police"]:
        changed = exiles = eligible = partners = 0
        tv = []
        for r in rows:
            stats.check(r, st)
            x = main.branch(r, st)
            base = main.branch(r, "protect")
            changed += x["day"]["votes"] != base["day"]["votes"]
            exiles += x["day"]["exile"] != base["day"]["exile"]
            for a in x["keys"]:
                v = a["options"][st]
                if st.endswith("repair") and v != a["old"]:
                    assert a["old"] != a["center"] and not a["keep"]
                eligible += a["old"] != a["center"] and not a["keep"]
                partners += v is not None and r["info"]["roles"][v] == "p"
                tv.append(a["tv"][st])
        if st == "sealed_repair":
            assert exiles == 0
        row = dict(
            n=len(rows),
            changed=changed,
            eligible=eligible,
            exiles=exiles,
            partners=partners,
            tv=sum(tv) / len(tv),
            hunters={},
        )
        for h in test.CFG["mafia"]:
            a, b = zip(*series(st, h))
            c, d = zip(*series("protect", h))

            def diff(u, v):
                x = stats.comparison(u, v)
                x.pop("adjusted")
                if st == "repair" and h == "joint":
                    x["adjusted"] = min(1.0, 4 * x["p"])
                return x

            row["hunters"][h] = dict(
                hit=sum(a), win=sum(b), hit_change=diff(a, c), win_change=diff(b, d)
            )
        result[st] = row
    return result


def summary():
    return {s: evaluate(stats.read(test.ROOT, s)) for s in ("test", "stress")}


if __name__ == "__main__":
    exp.dump(test.ROOT / "summary.json", summary())
