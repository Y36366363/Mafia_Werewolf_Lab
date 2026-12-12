import importlib
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    runner = importlib.import_module("run_natural_countervotes_v54")
    previous = importlib.import_module("run_natural_countervotes_v52")
finally:
    sys.path.remove(str(SCRIPTS))


def test_default_carries_out_v52_night_choice_and_follows_same_legal_history():
    seed = 244000062
    cfg = runner.load(runner.CONFIG)
    spec, q = runner.setup(cfg)
    game = runner.play(spec, q, seed, "default", cfg["modes"], "always", "neutral", True)
    old = previous.natural(spec, q, "always", seed, screen_only=False)
    assert game["target"] in game["pair"]
    assert game["target"] == old["selection"]["target"]
    assert game["events"] == old["events"]
    assert game["win"] == old["win"]
    assert not game["survives"] and not game["eligible"]


def test_copied_payload_uses_a_legal_report_template_outside_old_screen():
    cfg = runner.load(runner.CONFIG)
    spec, q = runner.setup(cfg)
    game = runner.play(spec, q, 249000000, "default", cfg["modes"],
                       "original", "neutral", True)
    messages = [event["payload"] for event in game["events"]
                if event["day"] == 2 and event["event"] == "message"]
    assert any(msg["speaker"] == 7 and msg["kind"] == "report"
               and msg["target"] == 8 and msg["verdict"] is True for msg in messages)
