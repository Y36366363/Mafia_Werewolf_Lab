"""Offline recomputation of v70 archives; never load model weights or API credentials."""

from pathlib import Path
import json, sys
from unittest.mock import patch
from scripts import analyze_ally_v70 as analysis
from scripts import analyze_replication_v70 as votes
from scripts import analyze_local_v70 as small
from scripts import sensitivity_v70 as sense
from scripts import readapt_v70 as adapt
from scripts import matched_ballot_v70 as matched
from scripts import agreement_v70 as agree
from scripts import figures_v70 as figures

main, late, live = analysis.main, analysis.late, votes.live
load = analysis.load
run = main.run


def plain(x):
    return json.loads(json.dumps(x))


def verify_models():
    cases = live.cases(16)
    source = live.sample
    all_rows = run.read(source.ROOT, "cases")
    idx = source.seeds()
    assert {r["seed"] for r in all_rows} <= set(idx)
    assert len({(r["seed"], r["attack"]) for r in all_rows}) == len(all_rows)
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        for c in cases:
            assert plain(source.diag.probe(c["seed"], c["attack"], main.lab.MODEL)) == c
    attempts = live.replay()
    assert attempts == load(live.ROOT / "decoded.json")
    assert votes.compare(cases, attempts) == load(live.ROOT / "summary.json")
    assert agree.analyze() == load(live.ROOT / "agreement.json")
    assert sense.main() == load(main.ROOT / "sensitivity.json")
    return {
        k: dict(
            attempts=d["attempts"],
            invalid=sum(x is None for p in d["picks"] for x in p.values()),
            complete=sum(votes.complete(p) for p in d["picks"]),
        )
        for k, d in attempts.items()
    }


def verify_games():
    results = matched.analyze()
    assert results == load(matched.ROOT / "summary.json")
    for name, svg in figures.generate().items():
        assert (Path("docs") / name).read_text() == svg
    out = {"matched_active": results["active"]}
    for module in (main, late, adapt):
        if module is adapt:
            results = adapt.analyze()
            sections = ["holdout"]
        else:
            results = analysis.analyze(module)
            sections = ["train", "test", "stress"]
        assert results == load(module.ROOT / "summary.json")
        for s in sections:
            rows = run.read(module.ROOT, s)
            chosen = [rows[0], rows[-1]]
            cfg = main.CFG if module is main else late.CFG
            for st in cfg["police"][1:]:
                first = next(
                    (
                        r
                        for r in rows
                        if main.branch(r, st) != main.branch(r, "protect")
                    ),
                    None,
                )
                if first and first not in chosen:
                    chosen.append(first)
            idx = [r["seed"] for r in chosen]
            task = main.task if module is main else late.task
            assert plain(task(idx)) == chosen
            out[module.ROOT.name + "-" + s] = idx
    return out


def verify_local():
    report = small.analyze()
    assert report == load(small.local.ROOT / "summary.json")
    return list(small.local.MODELS)


def hashes():
    roots = [
        main.ROOT,
        late.ROOT,
        adapt.ROOT,
        matched.ROOT,
        live.ROOT,
        live.sample.ROOT,
        small.local.ROOT,
    ]
    files = [
        p
        for root in roots
        for p in root.iterdir()
        if p.is_file() and p.name != "verification.json"
    ]
    files.extend(Path("scripts").glob("*_v70.py"))
    files.extend(Path("docs") / name for name in figures.generate())
    files.extend([Path("mafia_lab/ally_v70.py"), Path("tests/test_ally_v70.py")])
    return {str(p): main.digest(p) for p in sorted(files)}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if "--core" in sys.argv:
        print(json.dumps(dict(games=verify_games(), calls=verify_models()), indent=2))
    else:
        print(
            json.dumps(
                dict(
                    games=verify_games(),
                    calls=verify_models(),
                    controls=verify_local(),
                    hashes=hashes(),
                ),
                indent=2,
            )
        )
