import importlib
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    runner = importlib.import_module("run_countervote_factorial_v55")
finally:
    sys.path.remove(str(SCRIPTS))


def test_factorial_endpoints_preserve_v54_and_components_are_independent():
    seed = 248000034  # archived v54 example, outside both v55 batches
    cfg = runner.load(runner.CONFIG)
    spec, q = runner.prior.setup(cfg)
    row = runner.run_opening(spec, q, seed, "position")
    arms = row["arms"]
    for new, old in (("original", "original"), ("combined", "always")):
        for receiver in runner.RECEIVERS:
            replay = runner.prior.play(spec, q, seed, "position", ("position",), old, receiver)
            assert arms[new]["traces"][receiver] == replay["trace"]
    for arm, expected in (("original", (False, 9)), ("nomination", (True, 9)),
                          ("ballot", (False, 10)), ("combined", (True, 10))):
        response, = arms[arm]["responses"]
        assert (response["nominated"], response["target"]) == expected
        assert response["actor"] == 7 and response["source"] == 10
