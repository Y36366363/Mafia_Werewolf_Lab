from dataclasses import replace
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mafia_lab.engine import Role, from_roles, observe
from scripts import run_proposals_v62 as pilot


class ProposalTests(unittest.TestCase):
    def test_legal_views_differ_only_by_focal_identity(self):
        for board in pilot.CFG["starts"]:
            _, obs, _ = pilot.select(board)
            views = []
            for seat in [obs.player,*obs.teammates]:
                body = json.loads(pilot.prompt(obs,seat).splitlines()[-1])
                self.assertEqual(body.pop("you"),seat)
                self.assertFalse(set(body) & {"roles","investigations","seed","hit","town_win"})
                self.assertEqual(set(body["options"]),set(obs.alive) - set(body["mafia"]))
                self.assertFalse(any(e["kind"]=="role_reveal" for e in body["events"]))
                views.append(body)
            self.assertTrue(all(v == views[0] for v in views))
            with self.assertRaises(ValueError):
                pilot.prompt(obs, pilot.allowed(obs)[0])
            with self.assertRaises(ValueError):
                pilot.prompt(replace(obs,role=Role.POLICE),obs.player)

    def test_hidden_world_swap(self):
        a = observe(from_roles(["mafia","mafia","police","civilian"]),0)
        b = observe(from_roles(["mafia","mafia","civilian","police"]),1)
        self.assertEqual(pilot.prompt(a,1),pilot.prompt(b,1))

    def test_parse_and_one_move_replacement(self):
        for board in pilot.CFG["starts"]:
            seed, view, baseline = pilot.select(board)
            for malformed in (None, 1, "true","-1","00","2.0","I vote 3", "99",str(view.player)):
                self.assertIsNone(pilot.parse(malformed,view))
            with self.assertRaises(ValueError):
                pilot.simulate(board,seed,view.player)
            for choice in pilot.allowed(view):
                self.assertEqual(pilot.parse(" "+str(choice)+"\n",view),choice)
                obs, result = pilot.simulate(board,seed,choice)
                self.assertEqual(view,obs)
                self.assertEqual(result["target"],choice)
                if choice == baseline["target"]:
                    self.assertEqual(result,baseline)

    def test_capture_replay_without_network(self):
        def fake(provider, message):
            options = json.loads(message.splitlines()[-1])["options"]
            return dict(raw=str(options[0]))
        with TemporaryDirectory() as tmp, patch.object(pilot, "request", side_effect=fake) as request:
            out = Path(tmp)/"mock"
            pilot.capture(out)
            data = pilot.replay(out)
            self.assertEqual(request.call_count, 12*len(pilot.CFG["providers"]))
            for board,expected in (("224",2),("448",12)):
                for result in data[board]["providers"].values():
                    self.assertEqual(result["between"],dict(pairs=expected,different=0))
                    self.assertEqual(result["within"]["different"],0)
                    self.assertIsNotNone(result["representative"])

    def test_failure_stops_and_is_not_scored_as_a_vote(self):
        with TemporaryDirectory() as tmp, patch.object(pilot,"request",return_value={"error":"HTTP 429"}) as request:
            out = Path(tmp)/"failure"
            pilot.capture(out)
            self.assertEqual(request.call_count,len(pilot.CFG["providers"]))
            data = pilot.replay(out)
            for board in data.values():
                for result in board["providers"].values():
                    self.assertEqual(result["valid"],0)
                    self.assertIsNone(result["representative"])
                    self.assertEqual(result["within"]["pairs"],0)


class PassAuditTests(unittest.TestCase):
    def test_archive_and_action_boundary(self):
        from scripts.audit_views_v62 import audit
        from scripts.pass_response_v62 import run, summary
        root = Path("results/v62_views")
        archived = json.loads((root/"audit.json").read_text())
        self.assertEqual(archived["cases"],audit())
        results = json.loads((root/"summary.json").read_text())
        for board,start in (("224",269000000),("448",270000000)):
            rows = [json.loads(line) for line in (root/(board+".jsonl")).read_text().splitlines()]
            self.assertEqual(rows[:5],run(board,start,5))
            self.assertEqual(results[board],summary(rows))
            self.assertEqual([r["seed"] for r in rows],list(range(start,start+1024)))
            for r in rows:
                if r["choices"]:
                    self.assertIn(r["response"]["target"], r["choices"])
                    self.assertTrue(r["response"]["hit"])
                else:
                    self.assertEqual(r["response"],r["base"])
            counts = archived["audit"][board]
            reached = [r for r in counts["rows"] if "passed" in r]
            self.assertEqual(len(reached),counts["reached"])
            self.assertEqual(counts["pass_seats"],sum(len(r["passed"]) for r in reached))
            self.assertTrue(all(set(r["passed"]) <= set(r["live_police"]) for r in reached))


class LiveArchiveTests(unittest.TestCase):
    def test_only_offline_replay_and_count_unique_attempts(self):
        from scripts.gemini_followup_v62 import replay
        from scripts.complete_gemini_v62 import completed
        roots = [Path("results")/d for d in ("v62","v62_gemini","v62_completed")]
        with patch.object(pilot,"request",side_effect=AssertionError("offline only")):
            reports = [pilot.replay(roots[0]),replay(roots[1]),completed()]
        for root,report in zip(roots,reports):
            self.assertEqual(report,json.loads((root/"summary.json").read_text()))
        calls = [list(map(json.loads,(root/"calls.jsonl").read_text().splitlines())) for root in roots]
        attempts = calls[0] + calls[1] + calls[2][7:]
        self.assertEqual(len(attempts),24)
        self.assertEqual(sum("error" in row for row in attempts),3)
        self.assertEqual(sum("raw" in row for row in attempts),21)
        self.assertEqual(reports[0]["448"]["providers"]["deepseek"]["between"]["different"],8)
        self.assertEqual(reports[2]["448"]["within"],dict(different=0,pairs=4))
