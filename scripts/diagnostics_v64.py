"""Exploratory splits for the day-one filter and a direct reporter-kill benchmark."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from scripts.analyze_mechanisms_v64 import CFG, get, read, effect


def inspect(rows):
    first = defaultdict(Counter)
    threshold = Counter()
    benchmark = []
    examples = {}
    for row in rows:
        base = get(row, "position-combined-M2")
        path = base["path"]
        if path and path["p"][0] == "clear" and path["m"][0] == "match":
            _, police, clear = path["p"]
            _, mafia, hit = path["m"]
            c = first["same" if hit == clear else "different"]
            c["n"] += 1
            c["both_survive"] += base["enter"]
            c["exile_mafia"] += base["exiles"][0] == mafia
            c["exile_police"] += base["exiles"][0] == police
            c["exile_target"] += base["exiles"][0] == hit
            c["target_in_pool"] += any(hit in pool for p, pool, t in base["pool"])
            c["target_ranked_first"] += any(t == hit for p, pool, t in base["pool"])
            c["lottery_survive"] += get(row, "start-lottery")["enter"]
            for v, t in base["votes"][0]:
                if row["roles"][v] == "c" and v != hit:
                    c["other_civilians"] += 1
                    c["others_vote_hit"] += t == hit
            roles = row["roles"]
            votes = dict(base["votes"][0])
            k = roles.count("m")
            if (
                hit != clear
                and roles[hit] == "c"
                and roles[base["n1"]] == "c"
                and not any(roles[v] == "m" and t == hit for v, t in votes.items())
            ):
                # A conditional vote-count bound. Do not use hidden roles in agents.
                defenders = {v for v in votes if roles[v] == "p"} | {hit}
                others = {v for v in votes if roles[v] == "c" and v != hit}
                assert len(defenders) == k + 1 and len(others) == 2 * k - 2
                assert all(votes[v] == mafia for v in defenders)
                yes = sum(votes[v] == hit for v in others)
                count = sum(t == mafia for t in votes.values())
                assert sum(t == hit for t in votes.values()) == yes
                threshold["n"] += 1
                threshold["all_bystanders"] += yes == len(others)
                threshold["above"] += yes > count
                threshold["tied"] += yes == count
                threshold["exile_target"] += base["exiles"][0] == hit
                threshold["exile_target_from_tie"] += (
                    base["exiles"][0] == hit and yes == count
                )
                if yes < count:
                    assert base["exiles"][0] != hit
                if yes > count:
                    assert base["exiles"][0] == hit
            if base["compare"] and base["exiles"][0] == hit:
                examples.setdefault("clear_match_survived", row["seed"])
            if not base["enter"] and get(row, "start-lottery")["enter"]:
                examples.setdefault("clear_match_rescued", row["seed"])
        if (
            path
            and path["p"][0] == "match"
            and path["m"][0] == "early"
            and base["compare"]
        ):
            examples.setdefault("no_reply", row["seed"])
        b = get(row, "alternate") if row["plans"] else base
        benchmark.append(b)
        if row["plans"]:
            assert row["roles"][b["n2"]] == "p"
            if get(row, "team-talk")["win"] < get(row, "team-independent")["win"]:
                examples.setdefault("talk", row["seed"])
    comparisons = {}
    for key in ("position-combined-M2", "team-talk", "team-shared", "team-independent"):
        comparisons[key] = effect(
            [b["win"] - get(r, key)["win"] for b, r in zip(benchmark, rows)]
        )
    return dict(
        clear_match=first,
        threshold=threshold,
        always_reporter_wins=sum(b["win"] for b in benchmark),
        reporter_differences=comparisons,
        examples=examples,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            {b: inspect(read(Path(sys.argv[1]), b)) for b in CFG["boards"]}, indent=2
        )
    )
