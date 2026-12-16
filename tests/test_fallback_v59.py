import importlib
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    study = importlib.import_module("run_fallback_v59")
finally:
    sys.path.remove(str(SCRIPTS))


def test_fallback_preserves_inherited_controls_and_only_draws_on_double_challenges():
    spec, q = study.prior.setup(study.load(study.CONFIG))
    for night, parent, seeds in (
        ("position", study.position, (252000003, 252000017, 252000000, 252000029)),
        ("uniform", study.uniform, (254000020, 254000000, 254000026, 254000119)),
    ):
        for index, seed in enumerate(seeds):
            reference = parent.play(spec, q, seed, night, "combined", "challenge")
            old = study.play(spec, q, seed, night, "combined", False)
            new = study.play(spec, q, seed, night, "combined", True)
            assert old["events"] == reference["events"]
            assert old["prefix"] == new["prefix"]
            assert bool(old["eligible"]) == (index == 0)
            if index:
                assert old["events"] == new["events"]
            else:
                for player in new["eligible"]:
                    assert new["ballots"][player] == new["calls"][study.coin(seed, player)]
                assert len(set(new["ballots"][p] for p in new["eligible"])) == 2


def test_split_uses_both_calls_and_the_requested_voter_set():
    game = dict(eligible=[1, 2, 3], ballots=[[1, 7], [2, None], [3, 9], [4, 8]])
    assert not study.split(game, [7, 8])
    assert study.split(game, [7, 8], all_civilians=True)
