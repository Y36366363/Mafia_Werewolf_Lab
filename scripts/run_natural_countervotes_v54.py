"""Evaluate countervote receivers under three Night 2 kill policies without protection."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import platform
import shutil

import scipy

from run_corroborated_hit_v44 import ROOT, digest, save_gzip, save_json
from run_countervote_components_v51 import load_study
from run_natural_countervotes_v52 import proportion
from verify_countervote_components_v51 import load
from mafia_lab.countervote_components_v51 import CountervoteComponentsAPI
from mafia_lab.natural_countervote_metrics_v54 import OPPONENTS, RECEIVERS, summarize_mode
from mafia_lab.natural_kill_policies_v54 import choose_natural_target
from mafia_lab.police_execution_experiment_v26 import hash_events
from mafia_lab.policies import teammates
from mafia_lab.returning_sources_v47 import ReportTimingAPI, original_pair
from mafia_lab.simulation import continue_game, decision_rng, opening

WORKSHOP = ROOT / "workshop/countervotes"
CONFIG = WORKSHOP / "experiment_v54.json"
DEFAULT_OUTPUT = WORKSHOP / "results/v54"


class NaturalCountervotesAPI(CountervoteComponentsAPI):
    def __init__(self, cooperation, relay, q, pace, receiver, seed, mode, modes):
        super().__init__(cooperation, relay, q, pace, receiver)
        self.seed, self.mode, self.modes = seed, mode, modes
        self.entering_pair = ()
        self.targets = {}

    def choose_kill(self, obs, policy, rng):
        if obs.day != 1:
            return super().choose_kill(obs, policy, rng)
        # Bypass the protection redirect while preserving the ordinary draw
        # stream also used to prepare a report after selecting the victim.
        original = ReportTimingAPI.choose_kill(self, obs, policy, rng)
        self.targets = {
            mode: choose_natural_target(obs, original, mode,
                                        decision_rng(self.seed, obs.day, "v54_kill_tie"))
            for mode in self.modes
        }
        target = self.targets[self.mode]
        self.nights[-1]["target"] = target
        self.entering_pair = original_pair(obs)
        if self.entering_pair and target not in self.entering_pair:
            self.pair = self.entering_pair
            self.night_adjustment = dict(original=target, victim=target)
            fake = next((p for p in self.pair if p in teammates(obs)), None)
            if fake is not None:
                self.prepare_bluff(obs, fake, target, rng)
        return target

    def message(self, obs, policy, rng, context="day", override=None):
        message = super().message(obs, policy, rng, context, override)
        # The inherited last-words copier can attach a report payload to a
        # bare succession claim outside the old screened cohort.
        if message.kind == "police" and message.target is not None and type(message.verdict) is bool:
            return replace(message, kind="report")
        return message


def play(spec, q, seed, mode, modes, opponent, receiver, details=False):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = NaturalCountervotesAPI(cooperation, relay, q, opponent, receiver, seed, mode, modes)
    initial = opening(rules, good, mafia, seed, api)
    outcome = continue_game(initial, good, mafia, seed, decision_api=api,
                            public_ballots=True, trace=True)
    events = outcome.transcript
    roles = [role.value for role in initial.roles]
    target = api.targets.get(mode)
    assert target == next((e["payload"]["victim"] for e in events
                           if e["day"] == 2 and e["event"] == "night_death"), None)
    if api.pair:
        assert sorted(roles[p] for p in api.pair) == ["mafia", "police"]
    prefix, votes = [], {}
    for event in events:
        if event["day"] == 2 and event["event"] == "votes":
            votes = event["payload"]
            break
        prefix.append(event)
    reports = {e["payload"]["speaker"] for e in prefix
               if e["day"] == 2 and e["event"] == "message"
               and e["payload"]["kind"] == "report" and e["payload"]["context"] == "day"}
    civilians = {str(actor): nominee for actor, nominee in votes.items()
                 if roles[actor] == "civilian"}
    for row in api.comparisons:
        assert roles[row["player"]] == "civilian" and votes[row["player"]] == row["target"]
    day2_exit = next((e["payload"]["victim"] for e in events
                     if e["day"] == 2 and e["event"] == "day_death"), None)
    data = dict(
        pair=list(api.entering_pair), target=target, targets=api.targets,
        target_role=roles[target] if target is not None else None,
        pair_roles=[roles[p] for p in api.entering_pair],
        survives=bool(api.pair), reports=sorted(set(api.pair) & reports),
        eligible=bool(api.comparisons), comparisons_count=len(api.comparisons),
        triggered=sum(row["source"] is not None for row in api.comparisons),
        ballots=civilians, votes={str(actor): nominee for actor, nominee in votes.items()},
        win=outcome.good_win, exit=day2_exit,
        exit_role=roles[day2_exit] if day2_exit is not None else None,
        prefix=hash_events(prefix), trace=hash_events(events),
    )
    if details:
        data.update(events=events, roles=roles, comparisons=api.comparisons,
                    imitation=api.counter_attempts, bluff=api.bluff_plan)
    return data


def receivers_for(spec, q, seed, mode, modes, opponent, neutral, details):
    games = {"neutral": neutral}
    for receiver in RECEIVERS[1:]:
        games[receiver] = (play(spec, q, seed, mode, modes, opponent, receiver, details)
                           if neutral["eligible"] else neutral)
    for game in games.values():
        assert game["prefix"] == neutral["prefix"] and game["pair"] == neutral["pair"]
        assert game["reports"] == neutral["reports"] and game["targets"] == neutral["targets"]
        if game["votes"] == neutral["votes"]:
            assert game["trace"] == neutral["trace"]
    return games


def pack(games):
    neutral = games["neutral"]
    active = RECEIVERS[1:]
    changes = {r: sum(vote != neutral["ballots"][actor]
                      for actor, vote in games[r]["ballots"].items()) for r in active}
    assert all(game["ballots"].keys() == neutral["ballots"].keys() for game in games.values())
    return dict(day1_pair=bool(neutral["pair"]), pair=neutral["pair"],
                pair_roles=neutral["pair_roles"], night_target=neutral["target"],
                night_target_role=neutral["target_role"], survives=neutral["survives"],
                reports=neutral["reports"], eligible=neutral["eligible"],
                eligible_ballots=neutral["comparisons_count"],
                civilian_ballots=len(neutral["ballots"]),
                triggered={r: games[r]["triggered"] > 0 for r in active},
                changed={r: changes[r] > 0 for r in active}, changed_ballots=changes,
                wins={r: game["win"] for r, game in games.items()},
                day2_exit={r: game["exit"] for r, game in games.items()},
                traces={r: game["trace"] for r, game in games.items()})


def batch(job):
    spec, q, modes, seeds = job
    rows = []
    for seed in seeds:
        branches = {mode: {} for mode in modes}
        for opponent in OPPONENTS:
            first = play(spec, q, seed, modes[0], modes, opponent, "neutral")
            paths = {}
            for index, mode in enumerate(modes):
                target = first["targets"].get(mode)
                # Same outcome of the sole changed decision implies the same
                # continuation, including the report plan and all RNG keys.
                if target not in paths:
                    neutral = first if index == 0 else play(
                        spec, q, seed, mode, modes, opponent, "neutral")
                    assert neutral["targets"] == first["targets"]
                    paths[target] = pack(receivers_for(
                        spec, q, seed, mode, modes, opponent, neutral, False))
                branches[mode][opponent] = paths[target]
        rows.append(dict(seed=seed, modes=branches))
    return rows


def summarize(rows, modes):
    out = {}
    for mode in modes:
        openings = [dict(seed=row["seed"], **row["modes"][mode]) for row in rows]
        summary = summarize_mode(openings, len(modes))
        for opponent in OPPONENTS:
            group = [row[opponent] for row in openings]
            count = summary["opponents"][opponent]
            renewed = sum(len(row["reports"]) == 2 for row in group)
            count["coverage"]["dual_day2_reports"] = proportion(renewed, len(group))
            count["coverage"]["dual_day2_reports_given_survival"] = proportion(
                renewed, sum(row["survives"] for row in group))
            count["night_target_roles"] = dict(Counter(
                row["night_target_role"] or "none" for row in group))
            count["changed_night_targets_vs_default"] = sum(
                row["modes"][mode][opponent]["night_target"]
                != row["modes"]["default"][opponent]["night_target"] for row in rows)
            count["civilian_day2_ballots"] = sum(row["civilian_ballots"] for row in group)
            count["civilian_eligible_comparisons_on_neutral"] = sum(
                row["eligible_ballots"] for row in group)
            count["civilian_ballots_changed"] = {
                receiver: sum(row["changed_ballots"][receiver] for row in group)
                for receiver in RECEIVERS[1:]}
            for receiver in RECEIVERS[1:]:
                shift = Counter((row["wins"]["neutral"], row["wins"][receiver]) for row in group)
                assert sum(row["wins"][receiver] - row["wins"]["neutral"] for row in group
                           if row["survives"]) == shift[0, 1] - shift[1, 0]
                count.setdefault("win_flips", {})[receiver] = dict(gains=shift[0, 1], losses=shift[1, 0])
        out[mode] = summary
    return out


def select_cases(rows, modes):
    for mode in modes:
        for opponent in OPPONENTS:
            criteria = (
                ("survives", lambda x: x["survives"]),
                ("changed_day2_exile", lambda x: x["day2_exit"]["neutral"] != x["day2_exit"]["ballot_only"]),
                ("win_gain", lambda x: x["wins"]["neutral"] < x["wins"]["ballot_only"]),
            )
            if mode == "default":
                criteria = (("denied", lambda x: x["day1_pair"] and not x["survives"]),)
            for label, qualifies in criteria:
                row = next((row for row in rows if qualifies(row["modes"][mode][opponent])), None)
                if row is not None:
                    yield f"{mode}_{opponent}_{label}", row, mode, opponent


def cases_for(spec, q, rows, modes):
    cases = {}
    replayed = {}
    for label, row, mode, opponent in select_cases(rows, modes):
        seed = row["seed"]
        key = seed, mode, opponent
        if key not in replayed:
            neutral = play(spec, q, seed, mode, modes, opponent, "neutral", True)
            games = receivers_for(spec, q, seed, mode, modes, opponent, neutral, True)
            assert pack(games) == row["modes"][mode][opponent]
            replayed[key] = games
        cases[label] = dict(seed=seed, mode=mode, opponent=opponent, games=replayed[key])
    return cases


def source_hashes(path, hashes):
    frozen = load(path)
    hashes[str(path.relative_to(ROOT))] = digest(path)
    for relative, value in frozen["assets"].items():
        assert digest(path.parent / "source" / relative) == value
        if relative != "scripts/verify_countervote_components_v51.py":
            assert digest(ROOT / relative) == value
    for relative, expected in frozen["parents"].items():
        assert digest(ROOT / relative) == expected
        hashes[relative] = expected


def freeze(output, cfg, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v54.md", Path(__file__).resolve()]
    paths += [ROOT / name for name in (
        "mafia_lab/natural_kill_policies_v54.py", "mafia_lab/natural_countervote_metrics_v54.py",
        "tests/test_natural_kill_policies_v54.py", "tests/test_natural_countervotes_v54.py")]
    parents = {}
    for relative in (cfg["parent_freeze"], cfg["study_freeze"]):
        source_hashes(ROOT / relative, parents)
    assets = {str(path.relative_to(ROOT)): digest(path) for path in paths}
    frozen = dict(config=cfg, phase=phase, assets=assets, parents=parents,
                  python=platform.python_version(), scipy=scipy.__version__)
    path = output / "freeze.json"
    if not path.exists():
        for relative in assets:
            copy = output / "source" / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, copy)
        save_json(path, frozen)
    assert load(path) == frozen
    assert all(digest(output / "source" / relative) == expected
               for relative, expected in assets.items())


def setup(cfg):
    return load_study(load(ROOT / cfg["study_freeze"])["config"])


def seed_range(cfg, phase):
    span = cfg[phase]
    return range(span["seed_start"], span["seed_start"] + span["n"])


def verify(output):
    frozen = load(output / "freeze.json")
    cfg, phase = frozen["config"], frozen["phase"]
    freeze(output, cfg, phase)
    manifest = load(output / "manifest.json")
    for name, expected in manifest["files"].items():
        assert digest(output / name) == expected, name
    rows = load(output / "openings.json.gz")
    assert [row["seed"] for row in rows] == list(seed_range(cfg, phase))
    assert manifest["openings"] == len(rows)
    assert summarize(rows, cfg["modes"]) == load(output / "summary.json")
    spec, q = setup(cfg)
    # JSON converts transcript tuples and integer ballot keys.
    expected = json.loads(json.dumps(cases_for(spec, q, rows, cfg["modes"])))
    assert expected == load(output / "cases.json.gz")
    assert manifest["cases"] == len(expected)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("smoke", "freeze-only", "verify"):
        parser.add_argument(f"--{flag}", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    phase = "smoke" if args.smoke else "holdout"
    output = args.output or (DEFAULT_OUTPUT.with_name("v54_smoke") if args.smoke else DEFAULT_OUTPUT)
    if args.verify:
        result = verify(output)
        print(f"Verified {result['openings']} openings and {result['cases']} saved cases")
        return
    if (output / "manifest.json").exists():
        parser.error(f"already completed: {output}")
    output.mkdir(parents=True, exist_ok=True)
    cfg = load(CONFIG)
    freeze(output, cfg, phase)
    if args.freeze_only:
        print(f"Frozen {phase} inputs in {output}", flush=True)
        return
    spec, q = setup(cfg)
    modes = cfg["modes"]
    seeds = seed_range(cfg, phase)
    jobs = ((spec, q, modes, seeds[i:i+64]) for i in range(0, len(seeds), 64))
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for group in pool.map(batch, jobs):
            rows.extend(group)
            if len(rows) % 512 == 0 or len(rows) == len(seeds):
                print(f"Completed {len(rows)}/{len(seeds)} matched openings", flush=True)
    summary = summarize(rows, modes)
    cases = cases_for(spec, q, rows, modes)
    save_gzip(output / "openings.json.gz", rows)
    save_gzip(output / "cases.json.gz", cases)
    save_json(output / "summary.json", summary)
    names = ("freeze.json", "summary.json", "openings.json.gz", "cases.json.gz")
    manifest = dict(files={name: digest(output / name) for name in names},
                    openings=len(rows), cases=len(cases))
    save_json(output / "manifest.json", manifest)
    verify(output)


if __name__ == "__main__":
    main()
