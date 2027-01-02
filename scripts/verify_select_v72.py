"""Offline verification. Recompute selections, packets, actions and outcome summaries."""

import json
from pathlib import Path
from scripts import (
    audit_select_v72 as audit,
    analyze_anonymous_v72 as debate,
    trace_select_v72,
    local_anonymous_v72 as local,
    minority_v72 as extra,
    sensitivity_v72,
    figure_v72,
)

stats, lab, live = audit.stats, audit.lab, debate.lab
load = live.load


def files(root):
    for k, v in load(root / "freeze.json")["assets"].items():
        assert lab.digest(Path(k)) == v, k
    for k, v in load(root / "manifest.json").items():
        assert lab.digest(root / k) == v, k


def games():
    files(lab.ROOT)
    hist = lab.read(lab.ROOT, "online")
    seeds = set()
    with lab.context():
        for rep in hist:
            for seed, a, b, flags, w in rep["records"][::512]:
                _, x, g = lab.main.play(seed, lab.CFG["pool"][a], lab.CFG["mafia"][b])
                assert lab.gates(x) == flags and w == g["win"]
            if not rep["gated"]:
                seeds.update(r[0] for r in rep["records"])
        assert len(seeds) == lab.CFG["runs"] * lab.CFG["length"]
    checked = {}
    for s in ("test", "stress"):
        rows = lab.read(lab.ROOT, s)
        with lab.context():
            idx = lab.main.seeds(s)
        assert [r["seed"] for r in rows] == idx and not seeds.intersection(idx)
        seeds.update(idx)
        sample = [rows[0], rows[-1]]
        for st in lab.CFG["pool"]:
            r = next((r for r in rows if st not in r["aliases"]), None)
            if r and r not in sample:
                sample.append(r)
        checked[s] = [r["seed"] for r in sample]
        assert json.loads(json.dumps(lab.task(checked[s]))) == sample
        with lab.context():
            for r in sample:
                for st in lab.CFG["pool"]:
                    x = lab.main.branch(r, st)
                    for h in lab.CFG["mafia"]:
                        i, y, g = lab.main.play(r["seed"], st, h)
                        assert (
                            i == r["info"]
                            and lab.main.path(x, h) == g
                            and all(
                                json.loads(json.dumps(v)) == x[k] for k, v in y.items()
                            )
                        )
    z = stats.summary()
    assert z == load(lab.ROOT / "summary.json")
    assert audit.summary(z) == load(lab.ROOT / "audit.json")
    assert trace_select_v72.summary() == load(lab.ROOT / "continuations.json")
    return dict(distinct_seeds=len(seeds), unshared_replay=checked)


def constrained():
    files(live.cases.ROOT)
    files(local.ROOT)
    results = local.summary()
    assert results == load(local.ROOT / "summary.json")
    return {
        k: [x["primary"]["n"], x["primary"]["unique_correct"]]
        for k, x in results.items()
    }


def councils():
    for root in (live.cases.ROOT, live.ROOT):
        files(root)
    result = debate.summary()
    assert result == load(live.ROOT / "summary.json")
    assert sensitivity_v72.summary() == load(live.ROOT / "sensitivity.json")
    assert figure_v72.figure() == Path("docs/minority_v72.svg").read_text()
    for f in live.ROOT.glob("*.jsonl"):
        notes = {}
        for l in f.read_text().splitlines():
            r = json.loads(l)
            i, p, m, b = r["job"]
            o = json.loads(r["prompt"].splitlines()[1])
            assert set(o) <= set(
                "mafia alive speech votes you options your_proposal anonymous_notes".split()
            )
            assert (
                p in o["mafia"]
                and p == o["you"]
                and set(o["options"]) <= set(o["alive"]) - set(o["mafia"])
            )
            assert ("anonymous_notes" in o) == (m in ("text", "why", "votes", "both"))
            for note in o.get("anonymous_notes", []):
                assert (
                    set(note)
                    == dict(
                        why={"reason"},
                        text={"reason"},
                        votes={"choice"},
                        both={"reason", "choice"},
                    )[m]
                )
                if "reason" in note:
                    assert live.public_reason(note["reason"]) == note["reason"]
            notes[p, m, b] = o
        for p, m, b in notes:
            if m != "why":
                continue
            assert notes[p, "solo", b] == notes[p, "repeat", b]
            for x, y, z, t in zip(
                *(
                    notes[p, j, b]["anonymous_notes"]
                    for j in ("why", "both", "votes", "text")
                ),
                strict=True,
            ):
                assert (
                    x["reason"] == y["reason"]
                    and y["choice"] == z["choice"]
                    and len(x["reason"].split()) == len(t["reason"].split())
                )
    return {
        k: dict(
            attempts=r["attempts"],
            complete=r["primary"]["n"],
            minorities=r["primary"]["unique_correct"],
        )
        for k, r in result.items()
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    report = dict(games=games(), local=constrained())
    files(extra.ROOT)
    ext = extra.summary()
    assert ext == load(extra.ROOT / "summary.json")
    report["extra"] = {k: r["primary"]["unique_correct"] for k, r in ext.items()}
    if live.ROOT.exists():
        report["councils"] = councils()
    inputs = [
        Path("docs/minority_v72.svg"),
        *Path("scripts").glob("*_v72.py"),
        Path("tests/test_select_v72.py"),
    ]
    for root in (lab.ROOT, local.ROOT, extra.ROOT, live.cases.ROOT, live.ROOT):
        inputs.extend(root.glob("*.json"))
    report["digests"] = {
        str(f): lab.digest(f) for f in sorted(inputs) if f.name != "verification.json"
    }
    out = lab.ROOT / "verification.json"
    if out.exists():
        assert load(out) == report
    else:
        lab.dump(out, report)
    print(report["games"], report["local"], report.get("councils"))
