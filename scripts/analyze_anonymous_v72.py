"""Offline paired scoring of anonymous decisions and retention, with missingness bounds."""

from statistics import mean
from itertools import product
from math import comb
import json
from scripts import anonymous_v72 as lab

load = lab.load
ORDERS = list(product((0, 1), repeat=3))
MODES = ("propose", *lab.MODES)
PAIRS = [
    ("why", "votes"),
    ("why", "solo"),
    ("why", "text"),
    ("both", "votes"),
    ("votes", "solo"),
    ("repeat", "solo"),
    ("text", "solo"),
    ("why", "both"),
]


def average(items):
    if not items:
        return {}
    if isinstance(items[0], dict):
        return {k: average([x[k] for x in items]) for k in items[0]}
    return mean(items)


def score(i, c, record):
    v = lab.cases.view(c, i)
    ps = v["voters"]
    win = next(t for t, a in zip(v["options"], c["paths"]) if a["win"])
    officers = [t for t, a in zip(v["options"], c["paths"]) if a["police"]]

    def vote(m, p, b):
        t = record.get(m, {}).get(p, [None, None])[b]
        return t["choice"] if isinstance(t, dict) else t

    def picks(mode, order):
        return [vote(mode, p, b) for p, b in zip(ps, order)]

    answers = {m: [picks(m, o) for o in ORDERS] for m in MODES}
    packet = [x["choice"] if x else None for x in [record["packet"][p] for p in ps]]
    missing = sum(
        y is None
        for m in record
        if m != "packet"
        for pair in record[m].values()
        for y in pair
    )
    sub = sum(x is not None and x["reason"] is None for x in record["packet"].values())

    def bounds(m):
        return [
            mean(int(x.count(win) + mult * x.count(None) >= 2) for x in answers[m])
            for mult in (0, 1)
        ]

    limits = {m: bounds(m) for m in MODES}
    row = dict(
        seed=c["seed"],
        voters=ps,
        winning=win,
        packet=packet,
        filtered=sub,
        invalid=missing,
        limits=limits,
        complete=not missing and None not in packet,
    )
    if not row["complete"]:
        return row
    correct = packet.count(win)
    idx = packet.index(win) if correct == 1 else None

    def metric(m):
        def decide(x):
            choice = max(set(x), key=x.count)
            return dict(
                win=int(choice == win),
                hit=int(choice in officers),
                unanimous=int(len(set(x)) == 1),
                all_wrong=int(win not in x),
                personal=x.count(win) / 3,
                stay_majority=int(packet.count(choice) >= 2),
            )

        return dict(
            **average([decide(x) for x in answers[m]]),
            flip=mean(vote(m, p, 0) != vote(m, p, 1) for p in ps),
            first=mean(vote(m, p, b) == v["options"][b] for p in ps for b in (0, 1)),
        )

    def compare(a, b):
        delta = [
            int(x.count(win) >= 2) - int(y.count(win) >= 2)
            for x, y in zip(answers[a], answers[b])
        ]
        return dict(
            delta=mean(delta),
            gain=delta.count(1) / 8,
            loss=delta.count(-1) / 8,
            robust_gain=int(min(delta) == 1),
            robust_loss=int(max(delta) == -1),
            switch=mean(vote(a, p, j) != vote(b, p, j) for p in ps for j in (0, 1)),
        )

    metrics = {m: metric(m) for m in MODES}
    contrasts = {a + "-" + b: compare(a, b) for a, b in PAIRS}
    minority = {}
    if idx is not None:
        for m in lab.MODES:
            minority[m] = dict(
                retain=mean(x[idx] == win for x in answers[m]),
                rescue=metrics[m]["win"],
                lost_all=metrics[m]["all_wrong"],
            )
    row.update(
        correct=correct,
        projection=mean(
            packet[j] == packet[k] for j in range(3) for k in range(3) if j != k
        ),
        initial_sensitive=len({int(x.count(win) >= 2) for x in answers["propose"]}) > 1,
        minority=minority,
        metrics=metrics,
        contrasts=contrasts,
        ballots={m: [picks(m, o) for o in [(0, 0, 0), (1, 1, 1)]] for m in MODES},
    )
    return row


def sign_test(diff):
    a, b = sum(x > 0 for x in diff), sum(x < 0 for x in diff)
    return dict(
        positive=a,
        negative=b,
        tied=len(diff) - a - b,
        p=min(
            1.0, 2 * sum(comb(a + b, k) for k in range(min(a, b) + 1)) / 2 ** (a + b)
        ),
    )


def summarize(rows):
    focus = [x for x in rows if x["correct"] == 1]
    return dict(
        n=len(rows),
        unique_correct=len(focus),
        metrics=average([x["metrics"] for x in rows]),
        contrasts=average([x["contrasts"] for x in rows]),
        minority=average([x["minority"] for x in focus]),
        win_test=sign_test([x["contrasts"]["why-votes"]["delta"] for x in rows]),
        retain_test=sign_test(
            [
                x["minority"]["why"]["retain"] - x["minority"]["votes"]["retain"]
                for x in focus
            ]
        ),
        projection=mean(x["projection"] for x in rows) if rows else None,
        initial_sensitive=sum(x["initial_sensitive"] for x in rows),
        majority_correct=sum(x["correct"] >= 2 for x in rows),
    )


def provider(cases, name):
    attempts = errors = retries = 0
    rows = []
    for i, c in enumerate(cases):
        lines = [
            json.loads(l)
            for l in (lab.ROOT / f"{name}-{i:02}.jsonl").read_text().splitlines()
        ]
        attempts += len(lines)
        retries += sum(r["retry"] > 0 for r in lines)
        errors += sum("error" in r for r in lines)
        assert len(lines) <= 45
        it = iter(lines)

        def call(job, j, msg):
            r = next(it)
            assert (r["job"], r["retry"], r["prompt"]) == (job, j, msg)
            return r

        result = lab.survey(i, lab.cases.view(c, i), call)
        assert next(it, None) is None
        rows.append(score(i, c, result))
    valid = [x for x in rows if x["complete"]]
    limits = {
        a
        + "-"
        + b: [
            mean(x["limits"][a][j] - x["limits"][b][1 - j] for x in rows)
            for j in (0, 1)
        ]
        for a, b in PAIRS
    }
    return dict(
        attempts=attempts,
        errors=errors,
        retries=retries,
        invalid=sum(x["invalid"] for x in rows),
        filtered=sum(x["filtered"] for x in rows),
        all_deal_bounds=limits,
        primary=summarize(valid),
        unfiltered=summarize([x for x in valid if not x["filtered"]]),
        stable_initial=summarize([x for x in valid if not x["initial_sensitive"]]),
        rows=rows,
    )


def summary():
    meta = load(lab.ROOT / "freeze.json")
    cases = lab.cases.data(meta["n"])
    result = {k: provider(cases, k) for k in lab.api.MODELS}
    assert sum(r["attempts"] for r in result.values()) <= meta["cap"]
    common = set.intersection(
        *[{x["seed"] for x in r["rows"] if x["complete"]} for r in result.values()]
    )
    for r in result.values():
        r["common"] = summarize([x for x in r["rows"] if x["seed"] in common])
    return result


if __name__ == "__main__":
    lab.dump(lab.ROOT / "summary.json", summary())
