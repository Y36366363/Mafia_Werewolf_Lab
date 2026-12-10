import importlib
import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    runner = importlib.import_module("run_natural_countervotes_v52")
finally:
    sys.path.remove(str(SCRIPTS))


def test_natural_kill_carries_out_the_original_choice():
    # Historical v51 input, disjoint from the v52 smoke and holdout batches.
    seed = 244000062
    baseline = json.loads((runner.WORKSHOP / "experiment_v51.json").read_text())
    spec, q = runner.load_study(baseline)
    selected = runner.natural(spec, q, "always", seed)
    assert selected["target"] in selected["pair"]
    assert selected["live_nonteam_claimants"] == [selected["target"]]
    result = runner.natural(spec, q, "always", seed, screen_only=False)
    replay = runner.play(spec, q, baseline["arms"]["always_neutral"], seed, tuple(selected["pair"]), details=True)
    assert result["selection"] == selected
    assert replay["night"]["original"] == selected["target"]
    assert replay["night"]["victim"] != selected["target"]
    assert result["eligible_ballots"] == 0
    assert [e for e in result["events"] if e["day"] == 1] == [
        e for e in replay["events"] if e["day"] == 1]
    assert next(e["payload"]["victim"] for e in result["events"]
                if e["day"] == 2 and e["event"] == "night_death") == selected["target"]


def test_zero_return_has_an_upper_bound_and_no_conditional_effect():
    blocked = dict(pair=[1, 2], target=1, target_role="police", live_nonteam_claimants=[1])
    row = dict(seed=10, original=blocked, always=blocked, protected=blocked)
    summary = runner.summarize([row], {})
    assert summary["shared_day_one"] == 1
    assert summary["both_opponents_survival"]["count"] == 0
    assert summary["both_opponents_survival"]["ci95"][1] > 0
    assert summary["common_outcomes"] is None
    assert summary["opponents"]["always"]["paired_effects"] is None
