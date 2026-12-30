from dataclasses import replace
from itertools import product
import json
from pathlib import Path
from random import Random
import unittest

from mafia_lab.coordination_v61 import Decisions, disclosed, mafia_options, night_probe, town_vote
from mafia_lab.engine import Message, PublicEvent, Role, Rules, from_roles, observe, resolve_night, resolve_votes
from mafia_lab.policies import GoodPolicy, MafiaPolicy
from mafia_lab.simulation import continue_game
from scripts.run_coordination_v61 import CONFIG, openings, run_pair, summarize


class CoordinationTests(unittest.TestCase):
    def test_disclosure_timing_with_and_without_last_words(self):
        class Recorder(Decisions):
            def __init__(self):
                super().__init__("independent", 165)
                self.checks = []

            def message(self, obs, *args, **kwargs):
                self.checks.append((obs, kwargs["context"]))
                return super().message(obs, *args, **kwargs)

            def choose_kill(self, obs, *args):
                self.checks.append((obs, "kill"))
                return super().choose_kill(obs, *args)

        for reveal, words in product([False, True], [0, 3]):
            api = Recorder()
            state = resolve_night(from_roles(["police"]*4 + ["mafia"]*4 + ["civilian"]*8,
                                              Rules(last_words_limit=words)), 9, 5)
            continue_game(state, GoodPolicy(), MafiaPolicy(), 165, decision_api=api,
                          reveal_roles=reveal)
            self.assertTrue(any(c == "kill" and o.deaths[-1].cause == "vote" for o,c in api.checks))
            self.assertEqual(any(c == "last_words" for _,c in api.checks), bool(words))
            for obs, context in api.checks:
                visible = obs.deaths[:-1] if context == "last_words" else obs.deaths
                expected = {d.player: state.roles[d.player] for d in visible} if reveal else {}
                self.assertEqual(disclosed(obs), expected)
                if obs.role != Role.POLICE:
                    self.assertEqual(obs.investigations, ())

    def test_same_legal_night_view(self):
        a = observe(from_roles(["mafia","mafia","police","civilian"]), 0)
        b = observe(from_roles(["mafia","mafia","civilian","police"]), 1)
        self.assertEqual(night_probe(a, 100), night_probe(b, 100))
        self.assertEqual(mafia_options(a, (0, 1)), ())
        self.assertEqual(mafia_options(a, (0, 3)), (3,))
        with self.assertRaises(ValueError):
            mafia_options(replace(a, role=Role.CIVILIAN))

    def test_reveal_changes_both_sides_only_on_public_record(self):
        state = resolve_night(from_roles(["mafia","mafia","police","civilian","civilian",
                                          "civilian"]), 5, 0)
        state = resolve_votes(state, {0:None,1:None,2:None,3:None,4:1})
        # Use a strict plurality to eliminate the false claimant.
        state = replace(state, messages=(Message(1, "report", 2, True),))
        opened = replace(state, public_events=state.public_events + (
            PublicEvent("role_reveal",1,1,outcome="mafia"),))
        self.assertEqual(town_vote(observe(state,3),GoodPolicy(),Random(5)), 2)
        self.assertEqual(town_vote(observe(opened,3),GoodPolicy(),Random(5)), 4)
        self.assertEqual(mafia_options(observe(state,0),night=True), (2,3,4))
        self.assertEqual(mafia_options(observe(opened,0),night=True), (4,))

    def test_enumeration_and_coupling(self):
        cfg = json.loads(CONFIG.read_text())
        rows = list(openings(cfg,"224"))
        self.assertEqual(len({s.roles for _,s,_ in rows}), 420)
        tiny = list(openings(cfg,"112"))
        self.assertEqual(len({(s.roles,a) for _,s,a in tiny}),108)
        for opening in tiny:
            arms = run_pair((cfg, opening))["arms"]
            for mode in cfg["modes"]:
                self.assertEqual(arms["hidden_"+mode], arms["open_"+mode])
                self.assertFalse(arms["hidden_"+mode]["civilian_day2"])
            self.assertEqual(arms["hidden_shared"],arms["hidden_independent"])

    def test_archive_replay_and_metrics(self):
        cfg = json.loads(CONFIG.read_text())
        root = Path("results/v61")
        report = json.loads((root/"summary.json").read_text())
        for b, spec in cfg["boards"].items():
            rows = [json.loads(line) for line in (root/(b+".jsonl")).read_text().splitlines()]
            self.assertEqual(len(rows),spec["n"])
            self.assertEqual(len(set(r["seed"] for r in rows)), len(rows))
            report[b].pop("raw_sha256")
            self.assertEqual(report[b],summarize(rows,spec["design"]=="sample"))
            for r in rows:
                for prefix in ("open_", "hidden_"):
                    for mode in ("shared", "anchor"):
                        self.assertLessEqual(len(set(r["arms"][prefix+mode]["first"].values())),1)
            for idx, opening in enumerate(openings(cfg,b)):
                if idx in (0, len(rows)//2, len(rows)-1):
                    self.assertEqual(rows[idx],json.loads(json.dumps(run_pair((cfg,opening)))))
