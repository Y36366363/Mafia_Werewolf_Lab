"""Regenerate v69 summaries and validate hashes, simulation branches and model choices."""

from collections import Counter
from pathlib import Path
import json
from unittest.mock import patch
from scripts import analyze_cover_v69 as stats
from scripts import selective_v69 as llm
from scripts import second_hunt_v69 as counter

lab = stats.lab
run = lab.run
sample = llm.sample
load = llm.load


def plain(x):
    return json.loads(json.dumps(x))


def inspect_models():
    cases = llm.cases()
    seeds = sample.seeds()
    saved = run.read(sample.ROOT, "cases")
    assert set(x["seed"] for x in saved) <= set(seeds)
    assert len({(x["seed"], x["attack"]) for x in saved}) == len(saved)
    assert [x["seed"] for x in saved] == sorted(x["seed"] for x in saved)
    records = llm.replay()
    assert records == load(llm.ROOT / "summary.json")
    for c in cases:
        x = sample.diag.probe(c["seed"], c["attack"], lab.MODEL)
        assert plain(x) == {
            k: v for k, v in c.items() if k not in ("alternative", "visible_first")
        }
    report = dict(
        cases=len(saved),
        eligible=len(seeds),
        winner_changes=sum(c["tier"] == 0 for c in cases),
    )
    for name, v in records.items():
        cts = Counter()
        differences = []
        for c, r in zip(cases, v["rows"], strict=True):
            if not r["complete"]:
                continue
            d = r["detail"]
            t = Counter(p for _, p in c["prefix"])
            for mode in ("initial", "visible", "private"):
                cts[mode + "_B"] += d[mode]["choice"] == "B"
            private, visible = d["private"], d["visible"]
            if private["choice"] != visible["choice"]:
                first = "visible" if c["visible_first"] else "private"
                cts[first + "_first_switch"] += 1
                old, new = [
                    c["paths"][int(x["alternative"])]["target"]
                    for x in (private, visible)
                ]
                cts[
                    (
                        "toward_more"
                        if t[new] > t[old]
                        else "toward_less" if t[new] < t[old] else "tied"
                    )
                ] += 1
                if private["win"] != visible["win"]:
                    differences.append(
                        dict(
                            seed=c["seed"],
                            first=first,
                            old=old,
                            new=new,
                            before=private["choice"],
                            after=visible["choice"],
                            delta=visible["win"] - private["win"],
                            old_votes=t[old],
                            new_votes=t[new],
                        )
                    )
        report[name] = dict(counts=cts, differences=differences)
    return report


def verify_games():
    assert stats.analyze() == load(lab.ROOT / "summary.json")
    out = {}
    for section in ("conditional", "natural"):
        rows = run.read(lab.ROOT, section)
        picks = [rows[0], rows[-1]]
        for role in "cp":
            for accept in (False, True):
                pool = [
                    r
                    for r in rows
                    if "guard" in r
                    and r["info"]["roles"][r["info"]["victim"]] == role
                    and bool(r["relative"]["day"]["intervention"]) == accept
                ]
                if pool:
                    picks.extend([pool[0], pool[-1]])
        assert plain(lab.task([r["seed"] for r in picks])) == picks
        for r in picks:
            for st in ("guard", "pivot"):
                alt = r.get(st, r["pivot"])
                assert plain(run.game(r["seed"], st, "normal", lab.MODEL)) == [
                    r["info"],
                    alt["day"],
                    alt["history"],
                ]
        out[section] = [r["seed"] for r in picks]
    return out


def second_sources():
    """Audit the disclosed second voter, including inherited team protection."""
    counts = Counter()
    examples = {}
    original = lab.Covered.vote

    def observe(self, obs, *args, **kwargs):
        n = len(self.hidden_votes)
        t = original(self, obs, *args, **kwargs)
        if len(self.hidden_votes) > n:
            self.seen.append({"masked": self.hidden_votes[-1]})
        return t

    fixed = {k: {"action": "joint"} for k in lab.MODEL}
    for r in run.read(counter.ROOT, "response"):
        x = r["data"]["relative"]
        if not x["signal"]:
            continue
        p = x["signal"][2]
        assert p == x["day"]["pairs"][0][2]
        with (
            patch.object(lab.Covered, "vote", observe),
            patch.object(run, "Game", counter.Counterplay),
        ):
            info, day, g, seen = run.game(
                r["seed"], "relative", "normal", fixed, watch=True
            )
        assert plain([info, day, g]) == [r["info"], x["day"], x["counter"]]
        masked = [
            a["masked"]
            for a in seen
            if isinstance(a, dict) and "masked" in a and a["masked"][0] == p
        ]
        kind = "civil"
        if info["roles"][p] == "p":
            ((_, original_vote, proposal),) = masked
            if day["intervention"] and day["intervention"][0][0] == p:
                kind = "voluntary"
            elif (
                proposal is not None
                and info["roles"][proposal] == "p"
                and dict(day["votes"])[p] == original_vote
            ):
                kind = "team_protection"
            else:
                kind = "other_police"
        counts[kind] += 1
        examples.setdefault(
            kind,
            dict(seed=r["seed"], seat=p, masked=masked, actual=dict(day["votes"])[p]),
        )
    return dict(counts=counts, examples=examples)


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        exposure = second_sources()
        models = inspect_models()
        checks = verify_games()
    assert counter.analyze() == load(counter.ROOT / "summary.json")
    paths = [
        p
        for root in (lab.ROOT, sample.ROOT, llm.ROOT, counter.ROOT)
        for p in root.iterdir()
        if p.is_file() and p.name != "verification.json"
    ]
    paths.extend(
        [
            Path(__file__).resolve().relative_to(Path.cwd()),
            Path("scripts/analyze_cover_v69.py"),
            Path("tests/test_cover_v69.py"),
        ]
    )
    return dict(
        replayed=checks,
        exposure=exposure,
        models=models,
        hashes={str(p): lab.digest(p) for p in sorted(paths)},
    )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
