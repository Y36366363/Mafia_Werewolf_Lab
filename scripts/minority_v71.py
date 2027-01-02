"""Exploratory decomposition of consensus into correct and incorrect conformity."""

import json
from scripts import analyze_council_v71 as a

live = a.live


def detail(c, rec):
    voters = c["voters"]
    win = next(t["target"] for t in c["paths"] if t["win"])
    packet = [rec["packet"][p]["choice"] for p in voters]
    majority = max(set(packet), key=packet.count)
    # Counterfactual sensitivity of the INITIAL majority only. No imagined revisions.
    outcomes = [
        sum(rec["propose"][p][o]["choice"] == win for p, o in zip(voters, order)) >= 2
        for order in a.ORDERS
    ]
    police = {t["target"] for t in c["paths"] if t["police"]}
    out = {}
    for mode in live.MODES:

        def stats(orders):
            votes = [rec[mode][p][o] for p, o in zip(voters, orders)]
            solo = [rec["solo"][p][o] for p, o in zip(voters, orders)]
            chosen = max(set(votes), key=votes.count)
            return dict(
                police_hit=int(chosen in police),
                team_win=int(chosen == win),
                any_revision=int(votes != packet),
                unanimous_win=int(votes.count(win) == 3),
                unanimous_loss=int(votes.count(win) == 0),
                follows_majority=int(votes.count(majority) >= 2),
                loses_only_correct=int(solo.count(win) == 1 and votes.count(win) == 0),
                fixes_only_wrong=int(solo.count(win) == 2 and votes.count(win) == 3),
                loses_last_correct=int(win in solo and win not in votes),
                correct_to_wrong=sum(
                    x == win and y != win for x, y in zip(solo, votes)
                ),
                wrong_to_correct=sum(
                    x != win and y == win for x, y in zip(solo, votes)
                ),
            )

        out[mode] = a.averages([stats(order) for order in a.ORDERS])
    return dict(
        seed=c["seed"],
        voters=voters,
        win=win,
        packet=packet,
        majority=majority,
        projection=sum(
            x == y for i, x in enumerate(packet) for j, y in enumerate(packet) if i != j
        )
        / 6,
        initial_hit=int(majority in police),
        initial_order_win=sum(outcomes) / len(outcomes),
        initial_majority_sensitive=len(set(outcomes)) > 1,
        stable_initial=sum(
            rec["propose"][p][0]["choice"] == rec["propose"][p][1]["choice"]
            for p in voters
        ),
        stable_revisions=all(
            rec[m][p][0] == rec[m][p][1] for m in live.MODES for p in voters
        ),
        votes={m: [rec[m][p] for p in voters] for m in live.MODES},
        metrics=out,
    )


def summary():
    cases = live.data(8)
    providers = {}
    for name in live.api.MODELS:
        it = iter(
            map(json.loads, (live.ROOT / (name + ".jsonl")).read_text().splitlines())
        )

        def ask(job, j, msg):
            entry = next(it)
            assert (entry["job"], entry["retry"], entry["prompt"]) == (job, j, msg)
            return entry

        records = live.survey(cases, ask)
        assert next(it, None) is None
        rows = [
            detail(c, r) for c, r in zip(cases, records) if a.score(c, r)["complete"]
        ]
        providers[name] = dict(
            rows=rows, average=a.averages([x["metrics"] for x in rows])
        )
    common = set.intersection(
        *[{x["seed"] for x in d["rows"]} for d in providers.values()]
    )
    for name, d in providers.items():
        for key, subset in [
            ("common", [x for x in d["rows"] if x["seed"] in common]),
            ("stable", [x for x in d["rows"] if x["stable_revisions"]]),
        ]:
            d[key] = dict(
                n=len(subset), metrics=a.averages([x["metrics"] for x in subset])
            )
    return providers


if __name__ == "__main__":
    live.dump(live.ROOT / "minority.json", summary())
