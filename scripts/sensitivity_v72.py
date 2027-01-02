"""Exploratory diagnostics for filtering, order and selective attrition."""

from collections import Counter
from statistics import mean
import json
from scripts import analyze_anonymous_v72 as study

lab = study.lab


def audit(name, cases):
    log = []
    errors = Counter()
    filtered = Counter()
    examples = []
    identical = Counter()
    attempts = 0
    for i, c in enumerate(cases):
        f = lab.ROOT / f"{name}-{i:02}.jsonl"
        entries = [json.loads(s) for s in f.read_text().splitlines()]
        errors.update(r["error"] for r in entries if "error" in r)
        attempts += len(entries)
        it = iter(entries)
        answers = {}

        def ask(job, j, msg):
            r = next(it)
            assert (r["job"], r["retry"], r["prompt"]) == (job, j, msg)
            answers[tuple(job)] = r.get("raw")
            return r

        v = lab.cases.view(c, i)
        rec = lab.survey(i, v, ask)
        assert next(it, None) is None
        row = study.score(i, c, rec)
        if None in row["packet"]:
            continue
        seats = row["voters"]
        accepted = []
        fallback = 0
        for p, o in zip(seats, v["order"]):
            if not rec["propose"][p][o]:
                o = 1 - o
                fallback += 1
            reason = rec["packet"][p]["reason"]
            accepted.append(reason)
            if not reason:
                raw = (
                    answers[i, p, "propose", o]
                    .split("|")[-1]
                    .lower()
                    .strip()
                    .rstrip(".")
                )
                filtered.update(
                    [",".join(sorted(lab.BANNED & set(raw.split()))) or "format"]
                )
        correct = row["packet"].count(row["winning"])
        record = dict(
            seed=c["seed"],
            winning=row["winning"],
            accepted=accepted,
            fallback=fallback,
            correct=correct,
            complete=row["complete"],
        )
        if correct == 1:
            j = row["packet"].index(row["winning"])
            record["available"] = sum(
                a is not None for k, a in enumerate(accepted) if j != k
            )
            record["retention"] = {m: rec[m][seats[j]] for m in lab.MODES}
        if row["complete"]:
            # Count identical rendered prompts only, using the final attempt per job.
            latest = {tuple(x["job"]): x for x in entries}
            for who in seats:
                for b in (0, 1):
                    for left, right in (("why", "text"), ("repeat", "solo")):
                        a, z = (latest[i, who, k, b] for k in (left, right))
                        if a["prompt"] == z["prompt"]:
                            identical[left + "_pairs"] += 1
                            identical[left + "_changed"] += int(
                                a["raw"].strip() != z["raw"].strip()
                            )
            record["metrics"] = row["metrics"]
            record["minority"] = row["minority"]
            record["contrasts"] = row["contrasts"]
            record["initial_sensitive"] = row["initial_sensitive"]
            for p in seats:
                x = rec["propose"][p]
                if x[0]["reason"] and x[1]["reason"]:
                    examples.append(
                        (
                            x[0]["choice"] != x[1]["choice"],
                            x[0]["reason"] == x[1]["reason"],
                        )
                    )
        log.append(record)
    clean = [r for r in log if r["complete"]]

    def group(rows):
        return dict(
            n=len(rows),
            metrics=study.average([x["metrics"] for x in rows]),
            minority=study.average([x["minority"] for x in rows if x["correct"] == 1]),
            unique=sum(x["correct"] == 1 for x in rows),
        )

    conditional = [r for r in log if r["correct"] == 1]

    def retention_bounds(m):
        pairs = [v for r in conditional for v in r["retention"][m]]
        if not pairs:
            return []
        return [
            mean(
                int(v == r["winning"]) if v is not None else b
                for r in conditional
                for v in r["retention"][m]
            )
            for b in (0, 1)
        ]

    return dict(
        attempts=attempts,
        errors=dict(errors),
        usable_packets=len(log),
        fallback=sum(x["fallback"] for x in log),
        filter_reasons=dict(filtered),
        identical_prompts=dict(identical),
        order_pairs=len(examples),
        switches=sum(x for x, y in examples),
        same_reason_changed_vote=sum(x and y for x, y in examples),
        missing_aware_minority=len(conditional),
        retention_bounds={m: retention_bounds(m) for m in lab.MODES},
        correct_majority=group([x for x in clean if x["correct"] >= 2]),
        wrong_majority=group([x for x in clean if x["correct"] < 2]),
        split_majority=group([x for x in clean if x["correct"] in (1, 2)]),
        full_notes_for_minority=group([x for x in clean if x.get("available") == 2]),
        some_notes_for_minority=group([x for x in clean if x.get("available", 0) > 0]),
        no_substitution=group([x for x in clean if all(x["accepted"])]),
        summary=[
            {
                k: v
                for k, v in r.items()
                if k not in ("metrics", "contrasts", "minority")
            }
            for r in log
        ],
    )


def summary():
    cases = lab.cases.data(lab.load(lab.ROOT / "freeze.json")["n"])
    return {name: audit(name, cases) for name in lab.api.MODELS}


if __name__ == "__main__":
    lab.dump(lab.ROOT / "sensitivity.json", summary())
