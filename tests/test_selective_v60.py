import importlib
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    study = importlib.import_module("run_selective_v60")
finally:
    sys.path.remove(str(SCRIPTS))


def test_live_fallback_preserves_outside_and_abstention():
    for target in (None, 2):
        assert study.selective_draw(target, [3, 5], 123, 7) is None
    for target in (3, 5):
        assert study.selective_draw(target, [3, 5], 123, 7) == study.base.coin(123, 7)


def test_archive_examples_use_actual_votes_and_keep_unaffected_paths():
    spec, q = study.prior.setup(study.load(study.CONFIG))
    for seed, expected in ((256000006, "M1"), (256000446, "M0")):
        arm, games = study.run_arm(spec, q, seed, "position", "combined", details=True)
        assert games["M2"]["events"] == games[expected]["events"]
        assert games["M0"]["trace"] != games["M1"]["trace"]
        decisions = arm["M2"]["decisions"]
        assert all((d["draw"] is None) == (expected == "M0") for d in decisions)
        if expected == "M1":
            assert any(dict(r["visible"])[p] != vote for r in decisions
                       for p, vote in arm["M0"]["ballots"] if p in dict(r["visible"]))
    for seed in (254000000, 254000026, 254000119):
        arm, games = study.run_arm(spec, q, seed, "uniform", "combined", details=True)
        assert not arm["calls"]
        assert games["M2"]["events"] == games["M0"]["events"] == games["M1"]["events"]


def test_no_flips_retains_uncertainty_and_signs_reverse():
    cfg = study.load(study.CONFIG)
    tied = study.primary([0] * 100, cfg)
    low, high = tied["ci_simultaneous"]
    assert low < 0 < high and not tied["improved"]
    values = [1] * 30 + [-1] * 4 + [0] * 66
    positive = study.primary(values, cfg)
    negative = study.primary([-v for v in values], cfg)
    assert positive["improved"] and not negative["improved"]
    assert abs(positive["ci_simultaneous"][0] + negative["ci_simultaneous"][1]) < 1e-12
