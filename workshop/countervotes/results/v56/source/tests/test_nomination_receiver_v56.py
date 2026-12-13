from dataclasses import replace
import importlib
from pathlib import Path
import sys

from mafia_lab.engine import Message
from mafia_lab.nomination_receiver_v56 import nomination_challenges

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    runner = importlib.import_module("run_nomination_receiver_v56")
finally:
    sys.path.remove(str(SCRIPTS))


def test_nomination_requires_ordinary_turn_after_guilty_report_and_no_ballot():
    report = Message(4, "report", 11, True, "day", 1)
    talk = Message(11, "civilian", context="day", day=1)
    nominate = Message(11, "nominate", 4, context="day", day=1)
    assert nomination_challenges((report, talk, nominate, nominate), (0, 4)) == {
        0: [], 4: [11]}
    for messages in ((talk, report, nominate), (nominate, report, talk),
                     (replace(report, context="last_words"), talk, nominate),
                     (replace(report, verdict=False), talk, nominate),
                     (report, talk, replace(nominate, context="pk")),
                     (report, talk, replace(nominate, day=2))):
        assert nomination_challenges(messages, (0, 4)) == {0: [], 4: []}
    assert nomination_challenges((report, talk, nominate), (4, 11)) == {4: [], 11: []}


def test_nomination_only_changes_actual_play_and_inherited_cues_match_v55():
    # This archived example is outside both v56 seed batches.
    seed = 250000003
    cfg = runner.load(runner.CONFIG)
    spec, q = runner.prior.setup(cfg)
    row = runner.run_opening(spec, q, seed, "position")
    previous = runner.previous.run_opening(spec, q, seed, "position")
    for opponent in runner.OPPONENTS:
        for receiver in runner.previous.RECEIVERS:
            assert row["arms"][opponent]["traces"][receiver] == previous["arms"][opponent]["traces"][receiver]
    original, nomination = (row["arms"][a] for a in ("original", "nomination"))
    assert original["wins"]["nomination_only"] == 1 and nomination["wins"]["nomination_only"] == 0
    assert original["wins"]["challenge"] == nomination["wins"]["challenge"] == 1
    assert nomination["responses"][0]["nominated"]
    assert nomination["responses"][0]["target"] != nomination["responses"][0]["source"]
