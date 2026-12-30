"""Rebuild v65 rates from complete paired paths, with no survival filtering."""

from collections import Counter
import json
from pathlib import Path
import sys
from scripts.analyze_coordination_v63 import read, get, effect
from scripts.run_disclosure_v65 import CFG, ref


def outcome(rows, key):
    c = Counter()
    for r in rows:
        x = get(r, key)
        roles = r["roles"]
        c["n"] += 1
        c["wins"] += x["win"]
        c["d1_claim"] += any(
            day == 1 and slot != "last_words" for day, slot, *_ in x["claims"]
        )
        c["live"] += any(slot != "last_words" for _, slot, *_ in x["claims"])
        e = x["exits"][0]
        c["exile_mafia"] += e != None and roles[e] == "m"
        c["exile_police"] += e != None and roles[e] == "p"
        c["compare"] += bool(x["compare"])
        c["edited"] += bool(x["edits"])
        if len(x["nights"]) > 1:
            c["n2"] += 1
            c["n2_hit"] += roles[x["nights"][1]] == "p"
        if x["hunts"]:
            method = x["hunts"][0][1]
            c["public"] += method == "public"
            c["identified"] += method == "read"
            c["any_signal"] += bool(x["signals"])
            c["speech_signal"] += any(a for a, b in x["signals"].values())
            c["vote_signal"] += any(b for a, b in x["signals"].values())
            c["public_nights"] += sum(bool(public) for _, _, _, public in x["hunts"])
    return c


def contrast(rows, a, b, primary=False):
    pairs = [(get(r, a), get(r, b)) for r in rows]
    delta = [x["win"] - y["win"] for x, y in pairs]
    rec = effect(delta, primary)
    if primary:
        rec["bonferroni"] = min(1, len(CFG["primary"]) * len(CFG["hunters"]) * rec["p"])
    rec["examples"] = [
        next((r["seed"] for r, d in zip(rows, delta) if d == s), None) for s in (1, -1)
    ]
    rec["exit_changes"] = sum(x["exits"][0] != y["exits"][0] for x, y in pairs)
    return rec


def mix(rows, key, a, b):
    pairs = [(r[key], get(r, a)["win"], get(r, b)["win"]) for r in rows]
    return [
        dict(
            p=p,
            observed=sum(x if u < p else y for u, x, y in pairs),
            expected=sum(p * x + (1 - p) * y for _, x, y in pairs),
        )
        for p in CFG["probabilities"]
    ]


def summarize(board, rows):
    start, n = CFG["boards"][board]
    assert len(rows) == n
    keys = set(rows[0]["data"]) | set(rows[0]["alias"])
    assert len(keys) == 38
    for i, r in enumerate(rows):
        assert r["seed"] == start + i
        assert set(r["data"]) | set(r["alias"]) == keys
        assert (
            not set(r["data"]) & set(r["alias"])
            and set(r["alias"].values()) <= r["data"].keys()
        )
        roles = r["roles"]
        assert [roles.count(k) for k in "pmc"] == list(map(int, board))
        assert roles[r["first"]["leader"]] == "p"
        for name, g in r["data"].items():
            for votes in g["ballots"]:
                alive = dict(votes)
                assert len(alive) == len(votes)
                assert all(t is None or (p != t and t in alive) for p, t in votes)
            assert all(roles[int(p)] == "p" for p in g["signals"])
            assert all(roles[x] != "m" for x in g["nights"])
            if name == "position":
                continue
            assert len(g["hunts"]) + 1 == len(g["nights"]) and not g["compare"]
            for day, method, t, pub in g["hunts"]:
                assert g["nights"][day - 1] == t and (not pub or t in pub)
                assert all(roles[p] == "p" for p in pub)
                if method == "read":
                    assert str(t) in g["signals"] and day == 2 and not pub
                if pub:
                    assert method == "public"
            if "never" in name:
                assert all(c[1] == "last_words" for c in g["claims"])
            for d in (2, 3):
                if "day" + str(d) in name:
                    assert all(c[1] == "last_words" or c[0] >= d for c in g["claims"])
        for mode in CFG["policies"]:
            x, y = (get(r, h + "-" + mode) for h in CFG["hunters"])
            assert x["ballots"][0] == y["ballots"][0] and x["exits"][0] == y["exits"][0]
            if not x["signals"]:
                assert x == y
        for h in CFG["hunters"]:
            x = get(r, h + "-hit1")
            b = get(r, h + ("-first" if r["first"]["hit"] else "-day2"))
            assert x == b
    arms = {k: outcome(rows, k) for k in sorted(keys)}
    primary = {}
    sub = {}
    secondary = {}
    mixtures = {}
    for h in CFG["hunters"]:
        p = h + "-"
        for mode in CFG["primary"]:
            primary[p + mode] = contrast(rows, p + mode, p + "legacy", board == "448")
        secondary[p + "first-day2"] = contrast(rows, p + "first", p + "day2")
        for mode in CFG["mask_policies"]:
            for mask in CFG["masks"]:
                k = p + mode + "-" + mask
                secondary[k] = contrast(rows, k, p + mode)
        groups = {}
        for r in rows:
            info = r["first"]
            tag = (
                "dead"
                if info["dead_team"]
                else ("hit" if info["hit"] else "clear") + "-" + info["prior"]
            )
            groups.setdefault(tag, []).append(r)
        sub[h] = {
            k: dict(
                first=outcome(v, p + "first"),
                delay=outcome(v, p + "day2"),
                effect=contrast(v, p + "first", p + "day2"),
            )
            for k, v in sorted(groups.items())
        }
        mixtures[h] = mix(rows, "mix", p + "first", p + "day2")
    for t in CFG["sweep"]:
        mixtures[t] = mix(rows, "imitation", "chase-" + t, "natural-" + t)
    return dict(
        openings=n,
        executions=sum(len(r["data"]) for r in rows),
        arms=arms,
        primary=primary,
        secondary=secondary,
        subgroups=sub,
        mixtures=mixtures,
    )


def analyze(root):
    f = json.loads((root / "freeze.json").read_text())
    assert f["config"] == CFG
    for p, h in f["assets"].items():
        assert ref.digest(Path(p)) == h, p
    manifest = json.loads((root / "manifest.json").read_text())
    assert set(manifest) == {b + ".jsonl.gz" for b in CFG["boards"]}
    for p, h in manifest.items():
        assert ref.digest(root / p) == h
    return {b: summarize(b, read(root, b)) for b in CFG["boards"]}


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
