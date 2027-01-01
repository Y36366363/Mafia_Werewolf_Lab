"""Offline archive verification and exploratory mediation audit. No model calls."""

from collections import Counter
import json
from pathlib import Path
from unittest.mock import patch

from scripts import analyze_credibility_v68 as analysis
from scripts import deliberation_v68 as llm
from scripts import diagnostic_v68 as diag
from scripts import exposure_v68 as exposure
from scripts import run_credibility_v68 as run
from scripts import source_transfer_v68 as transfer

ROOT = Path("results/v68")
EXPOSURE = Path("results/v68_exposure")
MORE = Path("results/v68_transfer")
CASES = llm.INPUT.parent
digest = run.sim.ref.digest


def load(path):
    return json.loads(path.read_text())


def plain(value):
    return json.loads(json.dumps(value))


def sample_games(model):
    log = run.read(ROOT, "history")
    for i in (0, 256, 4095):
        block = i - i % run.CFG["block"]
        fit = run.policy(list(map(run.feedback, log[:block])), run.CFG)
        assert plain(run.one(log[i]["seed"], fit, block)) == log[i]
    checked = {}
    for name in ("test", "natural"):
        rows = run.read(ROOT, name)
        examples = [rows[i] for i in (0, len(rows) // 2, -1)]
        for r in examples:
            for v in r["data"].values():
                if v["trail"] is None:
                    v["trail"] = v["history"]
            assert plain(run.one(r["seed"], model, full=True)) == r
        checked[name] = [r["seed"] for r in examples]
        for op in run.ATTACKS:
            for style in ("pivot", "second"):
                stats = Counter()
                for r in rows:
                    x = r["data"][op + "-" + style]
                    move = x["day"]["intervention"]
                    if not move:
                        continue
                    base = r["data"][op + "-guard"]
                    p, old, target, passed, projection, idx = move[0]
                    assert x["day"]["votes"][:idx] == base["day"]["votes"][:idx]
                    assert x["day"]["votes"][idx] == [p, target]
                    assert base["day"]["votes"][idx] == [p, old]
                    assert style != "pivot" or (
                        passed
                        and projection[0] != projection[1]
                        and target in projection[1]
                    )
                    stats["cases"] += 1
                    a, b = [v["history"]["hunts"][0][2] == p for v in (x, base)]
                    stats["killed_only_after"] += a and not b
                    stats["killed_only_before"] += b and not a
                    stats["killed_in_both"] += a and b
                    stats["exile_changed"] += x["day"]["exile"] != base["day"]["exile"]
                    stats["winner_changed"] += (
                        x["history"]["win"] != base["history"]["win"]
                    )
                checked[name + "-" + op + "-" + style] = stats
    return checked


def verify_selection(model):
    for name, h in load(CASES / "freeze.json")["assets"].items():
        assert digest(Path(name)) == h
    for name, h in load(CASES / "manifest.json").items():
        assert digest(CASES / name) == h
    selected = llm.cases()
    records = run.read(CASES, "cases")
    assert diag.select(records) == selected
    eligible = set(run.seeds("diagnostic"))
    assert all(x["seed"] in eligible for x in records)
    totals = {}
    for attack in run.ATTACKS:
        group = [x for x in records if x["attack"] == attack]
        assert len(group) == len({x["seed"] for x in group})
        diff = [x["paths"][1]["win"] - x["paths"][0]["win"] for x in group]
        totals[attack] = dict(
            n=len(group),
            tiers=[sum(x["tier"] == i for x in group) for i in range(4)],
            gain=diff.count(1),
            loss=diff.count(-1),
        )
    for x in selected:
        assert plain(diag.probe(x["seed"], x["attack"], model)) == {
            k: v for k, v in x.items() if k != "alternative"
        }
    return totals


def mediated(cases, rows, gate):
    """Allow a revision with public information only if the first pair passes."""
    result = Counter()
    for c, r in zip(cases, rows, strict=True):
        assert c["seed"] == r["seed"]
        if not r["complete"]:
            continue
        ok = not c["pair"][-1][0] if gate == "credit" else c["accepted"]
        d = r["detail"]
        a, b = d["private"], d["visible" if ok else "private"]
        result["valid"] += 1
        result["visible_used"] += ok
        result["win"] += b["win"]
        result["mafia_exit"] += b["mafia_exit"]
        result["gain"] += b["win"] > a["win"]
        result["loss"] += b["win"] < a["win"]
    return result


def verify_calls():
    f = load(llm.ROOT / "freeze.json")
    assert f["providers"] == llm.MODELS and f["max_tokens"] == 128
    out = llm.replay()
    assert out == load(llm.ROOT / "summary.json")
    records = list(map(json.loads, (llm.ROOT / "calls.jsonl").read_text().splitlines()))
    for r in records:
        keys = {"you", "alive", "speech", "options"}
        if r["phase"] != "initial":
            keys.add("your_initial")
        if r["phase"] == "visible":
            keys.add("earlier_votes_in_order")
        assert set(json.loads(r["prompt"].split("\n")[1])) == keys
    return dict(
        calls=Counter(r["provider"] for r in records),
        statuses={
            k: Counter(
                x.get("error", "received") for x in records if x["provider"] == k
            )
            for k in out
        },
        hybrid={
            k: {g: mediated(llm.cases(), v["rows"], g) for g in ("credit", "guard")}
            for k, v in out.items()
        },
    )


def explain_exposure(model):
    """Replay every pivotal case and identify which public signal breaks the tie."""
    groups = {k: Counter() for k in "cp"}
    original = run.Game.choose_kill

    def observe(self, obs, obj, rng):
        t = original(self, obs, obj, rng)
        if obs.day == 1:
            self.seen.append((self.traces.copy(), obs))
        return t

    with patch.object(run.Game, "choose_kill", observe):
        for r in run.read(EXPOSURE, "exposure"):
            if "guard" not in r:
                continue
            i, d, g, events = run.game(r["seed"], "pivot", "normal", model, watch=True)
            assert plain([i, d, g]) == [r["info"], r["pivot"], r["history"][0]]
            traces, obs = events[-1]
            actor, _, target, _, _, k = d["intervention"][0]
            (first,) = [p for p, t in d["votes"][:k] if t == target]
            assert i["roles"][first] == "c"
            scores = {}
            for p, t in d["votes"]:
                if i["roles"][p] != "m" and p in obs.alive:
                    scores[p] = sum(traces.get(p, ())) + int(
                        t is not None and i["roles"][t] == "m"
                    )
            hit = r["joint"][0]["hunts"][0][2]
            assert max(scores, key=scores.get) == hit
            c = groups[r["role"]]
            c["n"] += 1
            c["last_report_same"] += any(
                m.context == "last_words"
                and m.speaker == i["victim"]
                and m.kind == "report"
                and m.verdict
                and m.target == target
                for m in obs.messages
            )
            c["first_survives"] += first in obs.alive
            c["first_vote_mismatch"] += traces.get(first, [False, False])[1]
            c["actor_vote_mismatch"] += traces.get(actor, [False, False])[1]
            c["actor_outranks_first"] += scores.get(actor, 0) > scores.get(first, 0)
            c["joint_hits_first"] += hit == first
            c["joint_hits_actor"] += hit == actor
            c["joint_hits_other"] += hit not in (first, actor)
    return groups


def main():
    if not __debug__:
        raise RuntimeError("verification requires assertions")
    assert analysis.analyze(ROOT) == load(ROOT / "summary.json")
    assert exposure.analyze(EXPOSURE) == load(EXPOSURE / "summary.json")
    assert transfer.analyze(MORE) == load(MORE / "summary.json")
    model = load(ROOT / "learned.json")
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        games = sample_games(model)
        signal = explain_exposure(model)
        cases = verify_selection(model)
    calls = verify_calls()
    paths = [
        p
        for folder in (ROOT, MORE, CASES, llm.ROOT, EXPOSURE)
        for p in folder.iterdir()
        if p.name != "verification.json" and p.is_file()
    ]
    paths.extend(
        [
            Path(__file__).relative_to(Path.cwd()),
            Path("tests/test_credibility_v68.py"),
            Path("scripts/analyze_credibility_v68.py"),
        ]
    )
    return dict(
        games=games,
        signal=signal,
        diagnostics=cases,
        models=calls,
        hashes={str(p): digest(p) for p in sorted(paths)},
    )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
