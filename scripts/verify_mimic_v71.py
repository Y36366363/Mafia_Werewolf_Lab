"""Offline verification of v71. Never instantiate models or contact providers."""

import json
from pathlib import Path
from unittest.mock import patch
from scripts import (
    attribution_v71 as attribution,
    analyze_repair_v71 as repair,
    figures_v71,
)
from scripts import analyze_council_v71 as social
from scripts import analyze_mimic_v71 as stats, minority_v71, audit_mimic_v71

exp, live = stats.exp, social.live
load = live.load


def verify_files(root):
    for k, v in load(root / "freeze.json")["assets"].items():
        assert live.digest(Path(k)) == v, k
    manifest = load(root / "manifest.json")
    for k, v in manifest.items():
        assert live.digest(root / k) == v, k


def verify_holdouts(module):
    seen = set()
    cfg = module.CFG
    for section in ("test", "stress"):
        rows = stats.read(module.ROOT, section)
        with patch.object(exp.main, "CFG", cfg):
            ids = exp.main.seeds(section)
        assert [r["seed"] for r in rows] == ids and len(ids) == cfg[section][1]
        assert not seen.intersection(ids)
        seen.update(ids)
        sample = [rows[0], rows[-1]]
        for st in cfg["police"][1:]:
            x = next((r for r in rows if st not in r["aliases"]), None)
            if x and x not in sample:
                sample.append(x)
        assert (
            json.loads(json.dumps(module.task([r["seed"] for r in sample]))) == sample
        )
    return seen


def verify_games():
    for root in (exp.ROOT, repair.test.ROOT):
        verify_files(root)
    a = verify_holdouts(exp)
    b = verify_holdouts(repair.test)
    start = exp.CFG["online"]
    train = set(range(start, start + exp.CFG["length"] * exp.CFG["runs"]))
    assert not a & b and not train & (a | b)
    with exp.context():
        for h in stats.read(exp.ROOT, "online"):
            for seed, i, j, w in h["records"][::1024]:
                assert (
                    exp.main.play(seed, exp.CFG["pool"][i], exp.CFG["mafia"][j])[2][
                        "win"
                    ]
                    == w
                )
    result = stats.summary()
    assert result == load(exp.ROOT / "summary.json")
    assert attribution.summary(result) == load(exp.ROOT / "attribution.json")
    assert audit_mimic_v71.summary() == load(exp.ROOT / "audit.json")
    assert repair.summary() == load(repair.test.ROOT / "summary.json")
    return dict(training=len(train), holdouts=len(a), follow_up=len(b))


def verify_councils():
    for root in (live.cases.ROOT, live.ROOT, social.local.ROOT):
        verify_files(root)
    cases = live.data(8)
    local = social.local_results(cases)
    assert local == load(social.local.ROOT / "summary.json")
    assert minority_v71.summary() == load(live.ROOT / "minority.json")
    assert figures_v71.generate() == Path("docs/council_v71.svg").read_text()
    official = social.official()
    assert official == load(live.ROOT / "summary.json")
    assert (
        sum(r["attempts"] for r in official.values())
        <= load(live.ROOT / "freeze.json")["cap"]
    )
    return {k: [r["attempts"], r["complete"]] for k, r in official.items()}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    report = dict(games=verify_games(), providers=verify_councils())
    files = [
        *Path("scripts").glob("*_v71.py"),
        Path("tests/test_mimic_v71.py"),
        Path("docs/council_v71.svg"),
    ]
    for root in (
        exp.ROOT,
        repair.test.ROOT,
        live.cases.ROOT,
        live.ROOT,
        social.local.ROOT,
    ):
        files.extend(root.glob("*.json"))
    report["digests"] = {
        str(f): live.digest(f)
        for f in sorted(set(files))
        if f.name != "verification.json"
    }
    path = exp.ROOT / "verification.json"
    if path.exists():
        assert report == load(path)
    else:
        exp.dump(path, report)
    print(report["games"], report["providers"])
