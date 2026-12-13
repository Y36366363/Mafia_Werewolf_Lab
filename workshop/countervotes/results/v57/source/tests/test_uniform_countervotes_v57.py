import importlib
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    runner = importlib.import_module("run_uniform_countervotes_v57")
finally:
    sys.path.remove(str(SCRIPTS))


def test_uniform_draw_uses_all_live_nonmafia_and_leaves_day_one_intact():
    # Previously archived v56 case, outside both v57 seed blocks.
    seed = 252000090
    cfg = runner.load(runner.CONFIG)
    spec, q = runner.prior.setup(cfg)
    position = runner.previous.play(spec, q, seed, "position", "combined", "neutral")
    uniform = runner.play(spec, q, seed, "uniform", "combined", "neutral")
    day_one = [event for event in uniform["events"] if event["day"] == 1]
    assert day_one == [event for event in position["events"] if event["day"] == 1]
    dead = {event["payload"]["victim"] for event in day_one
            if event["event"] in {"night_death", "day_death"}}
    candidates = [p for p, role in enumerate(uniform["roles"]) if role != "mafia" and p not in dead]
    assert uniform["night_pool"] == candidates
    assert set(uniform["pair"]).intersection(candidates)  # the genuine claimant can be drawn
    expected = runner.decision_rng(seed, 1, runner.DRAW_PHASE).choice(candidates)
    assert uniform["night_target"] == expected
    assert uniform["survives"] == (expected not in uniform["pair"])
