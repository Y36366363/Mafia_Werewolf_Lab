"""Recompute both summaries, audit team decisions and replay uncompressed policy grids."""

import gzip
import json
from pathlib import Path
from unittest.mock import patch
from scripts import run_adaptation_v66 as sim, masking_v66 as mask
from scripts.analyze_adaptation_v66 import analyze
from scripts.fit_adaptation_v66 import read


def clean(x):
    return json.loads(json.dumps(x))


def check_team(r):
    p = r["options"]
    if not p:
        assert r["a"] == r["b"]
        return 0
    roles = r["info"]["roles"]
    assert len(p["team"]) >= 2 and all(roles[t] == "m" for t in p["team"])
    assert p["team"] == sorted(p["team"])
    assert p["a"] != p["b"]
    for k in ("a", "b"):
        g = r[k]
        assert g["hunts"][0][2] == p[k] and not g["hunts"][0][3]
        assert roles[p[k]] != "m" and g["d1"] == r["a"]["d1"]
    n = len(p["team"])
    assert p["leader"] == p["gap"].index(max(p["gap"]))
    for tag, x in p["plans"].items():
        assert x["after"] == [x["before"][p["leader"]]] * n
        for i, seat in enumerate(p["team"]):
            actor = seat if tag == "private" else p["team"][0]
            u = sim.decision_rng(r["seed"], 1, "v65_peer", actor).random()
            predicted = [int(u < q) for q in p["probs"]]
            assert predicted == x["forecast"][i] and x["before"][i] == predicted[i]
            accept = (
                sim.decision_rng(r["seed"], 1, "v66_adopt", seat).random()
                < sim.CFG["adoption"]
            )
            assert x["partial"][i] == x["after" if accept else "before"][i]
    return n * (n - 1)


def verify():
    main = Path("results/v66")
    second = Path("results/v66_mask")
    for path, func in [(main, analyze), (second, mask.analyze)]:
        assert clean(func(path)) == json.loads((path / "summary.json").read_text())
    count = 0
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        for section in ["fit", "test"]:
            rows = read(main, section)
            for r in (rows[0], rows[len(rows) // 2], rows[-1]):
                full = clean(sim.one(r["seed"], full=True))
                assert full["info"] == r["info"]
                for rate in sim.CFG["noise_percent"]:
                    for t in sim.T:
                        for h in sim.H:
                            assert (
                                sim.get(r, rate, t, h) == full["data"][str(rate)][t][h]
                            )
                            count += 1
            del rows
        team = read(main, "team")
        pairs = sum(check_team(r) for r in team)
        for r in (team[0], team[len(team) // 2], team[-1]):
            assert clean(sim.team_row(r["seed"])) == r
        with gzip.open(second / "mask.jsonl.gz") as f:
            for i, line in enumerate(f):
                r = json.loads(line)
                for key in ["plain", "disguised"]:
                    for t in sim.T:
                        g = r[key][str(mask.RATE)].get(t)
                        if not g:
                            assert r["info"]["dead"]
                            continue
                        assert all(x["d1"] == g["chase"]["d1"] for x in g.values())
                        assert all(
                            not pub or p in pub
                            for x in g.values()
                            for _, _, p, pub in x["hunts"]
                        )
                if i not in (0, mask.N // 2, mask.N - 1):
                    continue
                full = clean(mask.one(r["seed"], full=True))
                assert full["info"] == r["info"]
                for k in ["plain", "disguised"]:
                    for t in sim.T:
                        for h in sim.H:
                            assert (
                                sim.get(mask.parts([r], k)[0], mask.RATE, t, h)
                                == full[k][str(mask.RATE)][t][h]
                            )
                            count += 1
    paths = [Path(__file__), *Path("tests").glob("test_*v66.py")]
    from scripts import confirm_adaptation_v66 as confirmation

    third = Path("results/v66_confirm")
    assert clean(confirmation.analyze(third)) == json.loads(
        (third / "summary.json").read_text()
    )
    from scripts import diagnostics_v66 as diag

    assert clean(diag.diagnostics()) == json.loads(
        (third / "diagnostics.json").read_text()
    )
    paths.append(Path(diag.__file__))
    for folder in [main, second, third]:
        paths.extend(p for p in folder.glob("*.json") if p.name != "verification.json")
    return dict(
        expanded_paths=count,
        confirmation_replays=36,
        team_replays=3,
        team_audits=len(team),
        directed_pairs_per_draw_type=pairs,
        checksums={
            str(p.resolve().relative_to(Path.cwd())): sim.ref.digest(p)
            for p in sorted(paths)
        },
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
