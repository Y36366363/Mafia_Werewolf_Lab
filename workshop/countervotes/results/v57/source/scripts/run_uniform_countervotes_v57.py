"""Stress-test the frozen v56 countervote receivers with uniform Night 2 kills."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import shutil

import scipy

import run_nomination_receiver_v56 as previous
from run_countervote_factorial_v55 import event_payload
from mafia_lab.countervote_statistics_v51 import _contrast
from mafia_lab.policies import teammates
from mafia_lab.returning_sources_v47 import ReportTimingAPI, original_pair
from mafia_lab.simulation import continue_game, decision_rng, opening

ROOT, WORKSHOP, prior = previous.ROOT, previous.WORKSHOP, previous.prior
load, digest = previous.load, previous.digest
OPPONENTS, RECEIVERS = previous.OPPONENTS, previous.RECEIVERS
CONFIG, DEFAULT_OUTPUT = WORKSHOP / "experiment_v57.json", WORKSHOP / "results/v57"
DRAW_PHASE = "v54_kill_tie"
ATTENUATION = {
    "total_joint": (1, 0, 0, -1),
    "joint_beyond_isolated_sum": (-1, 1, 1, -1),
}


class UniformStudy(previous.Study):
    def __init__(self, cooperation, relay, q, opponent, receiver, seed, mode):
        super().__init__(cooperation, relay, q, opponent, receiver, seed, mode)
        self.night_two_pool = ()

    def choose_kill(self, obs, policy, rng):
        if obs.day != 1:
            return super().choose_kill(obs, policy, rng)

        # As in v56, preserve the inherited draw stream for bluff preparation.
        ReportTimingAPI.choose_kill(self, obs, policy, rng)
        allies = teammates(obs)
        self.night_two_pool = tuple(sorted(set(obs.alive) - allies))
        victim = decision_rng(self.seed, obs.day, DRAW_PHASE).choice(self.night_two_pool)
        self.nights[-1]["target"] = victim
        self.entering_pair = original_pair(obs)
        if self.entering_pair and victim not in self.entering_pair:
            self.pair = self.entering_pair
            self.night_adjustment = dict(original=victim, victim=victim)
            fake_source = next((player for player in self.pair if player in allies), None)
            if fake_source is not None:
                self.prepare_bluff(obs, fake_source, victim, rng)
        return victim


def play(spec, q, seed, mode, opponent, receiver):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = UniformStudy(cooperation, relay, q, opponent, receiver, seed, mode)
    initial = opening(rules, good, mafia, seed, api)
    outcome = continue_game(initial, good, mafia, seed, decision_api=api,
                            public_ballots=True, trace=True)
    events = outcome.transcript
    roles = [role.value for role in initial.roles]
    first_votes = event_payload(events, 1, "votes", {})
    votes = event_payload(events, 2, "votes", {})
    night = event_payload(events, 2, "night_death", {}).get("victim")
    if api.night_two_pool:
        day1_dead = {e["payload"]["victim"] for e in events if e["day"] == 1
                     and e["event"] in {"day_death", "night_death"}}
        assert api.night_two_pool == tuple(p for p, role in enumerate(roles)
                                           if role != "mafia" and p not in day1_dead)
        assert night == decision_rng(seed, 1, DRAW_PHASE).choice(api.night_two_pool)
    else:
        assert night is None

    prefix = []
    for event in events:
        if event["day"] == 2 and event["event"] == "votes":
            break
        prefix.append(event)
    reports = {e["payload"]["speaker"] for e in prefix if e["day"] == 2
               and e["event"] == "message" and e["payload"]["kind"] == "report"
               and e["payload"]["context"] == "day"}
    if api.pair:
        assert sorted(roles[p] for p in api.pair) == ["mafia", "police"]
    assert len(api.counter_plans) == len(api.responses)
    for row in api.responses:
        assert roles[row["actor"]] == "mafia" and first_votes[row["actor"]] == row["target"]
        assert not api.force_nomination or row["nominated"]
    civilians = {p: target for p, target in votes.items() if roles[p] == "civilian"}
    assert all(civilians[row["player"]] == row["target"] for row in api.comparisons)
    return dict(
        roles=roles, events=events, pair=list(api.entering_pair), returns=sorted(reports & set(api.pair)),
        survives=bool(api.pair), night_target=night, night_pool=list(api.night_two_pool),
        votes=votes, ballots=civilians, responses=api.responses, comparisons=api.comparisons,
        win=outcome.good_win, exit=event_payload(events, 2, "day_death", {}).get("victim"),
        prefix=prior.hash_events(prefix), trace=prior.hash_events(events),
    )


def run_opening(spec, q, seed, mode, details=False):
    arms, replays = {}, {}
    for opponent in OPPONENTS:
        if opponent != "original" and not arms["original"]["responses"]:
            arms[opponent] = arms["original"]
            if details:
                replays[opponent] = replays["original"]
            continue
        neutral = play(spec, q, seed, mode, opponent, "neutral")
        games = {"neutral": neutral}
        for receiver in RECEIVERS[1:]:
            games[receiver] = (play(spec, q, seed, mode, opponent, receiver)
                               if neutral["comparisons"] else neutral)
        arms[opponent] = dict(previous.pack(games), night_pool=neutral["night_pool"])
        if details:
            replays[opponent] = games
    row = dict(seed=seed, arms=arms)
    return (row, replays) if details else row


def batch(job):
    spec, q, mode, seeds = job
    return [run_opening(spec, q, seed, mode) for seed in seeds]


def joint_attenuation(rows, alpha):
    tail_count = 2 * len(RECEIVERS[1:]) * sum(sum(map(abs, coefs))
                                               for coefs in ATTENUATION.values())
    result = {}
    for receiver in RECEIVERS[1:]:
        gains = [tuple(r["arms"][opponent]["wins"][receiver] - r["arms"][opponent]["wins"]["neutral"]
                       for opponent in OPPONENTS) for r in rows]
        result[receiver] = {}
        for name, coefficients in ATTENUATION.items():
            differences = [sum(c * g for c, g in zip(coefficients, gain, strict=True)) for gain in gains]
            result[receiver][name] = _contrast(differences, sum(map(abs, coefficients)),
                                               alpha / (2 * tail_count))
    return dict(tail_probabilities=tail_count, effects=result)


def summarize(rows, cfg):
    result = previous.summarize(rows, cfg)
    result["attenuation"] = joint_attenuation(rows, 1 - cfg["confidence"])
    shared = [r for r in rows if all(g["survives"] for g in r["arms"].values())
              and len({tuple(g["pair"]) for g in r["arms"].values()}) == 1]
    result["common_survivor_primary_pp"] = {
        name: 100 * sum(previous.interaction(r["arms"], c) for r in shared) / len(shared)
        if shared else None for name, c in cfg["primary"].items()
    }
    for opponent, arm in result["arms"].items():
        arm["coverage"] = dict(
            pair_to_return=prior.proportion(arm["dual_reports"], arm["day1_pairs"]),
            return_per_opening=prior.proportion(arm["dual_reports"], len(rows)),
            eligible_per_opening=prior.proportion(arm["eligible_openings"], len(rows)),
            eligible_given_return=prior.proportion(arm["eligible_openings"], arm["dual_reports"]),
        )
        arm["challenge_pathways"] = {}
        for cue, shapes in arm["shapes"].items():
            single = shapes["real_only"] + shapes["fake_only"]
            assert sum(shapes.values()) == arm["eligible_ballots"]
            arm["challenge_pathways"][cue] = dict(
                both_n=shapes["both"], eligible_ballots=arm["eligible_ballots"],
                single_n=single, single_favors_true_n=shapes["fake_only"],
                both_rate=shapes["both"] / arm["eligible_ballots"] if arm["eligible_ballots"] else None,
                single_favors_true_rate=shapes["fake_only"] / single if single else None,
            )
        branches = [r["arms"][opponent] for r in rows]
        arm["night_kills_day1_claimant"] = sum(g["night_target"] in g["pair"] for g in branches)
    return result


def cases_for(spec, q, rows, cfg):
    criteria = {
        "positive_delta_B": lambda r: previous.interaction(r["arms"], cfg["primary"]["delta_B"]) > 0,
        "positive_delta_P": lambda r: previous.interaction(r["arms"], cfg["primary"]["delta_P"]) > 0,
        "draw_removes_claimant": lambda r: (
            r["arms"]["original"]["night_target"] in r["arms"]["original"]["pair"]),
    }
    cases = {}
    for name, select in criteria.items():
        example = next((r for r in rows if select(r)), None)
        if example is not None:
            recovered, games = run_opening(spec, q, example["seed"], cfg["night_two"], details=True)
            assert recovered == example
            cases[name] = dict(seed=example["seed"], games=games)
    return cases


def freeze(output, cfg, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v57.md", Path(__file__).resolve(),
             ROOT / "tests/test_uniform_countervotes_v57.py"]
    assets = {str(path.relative_to(ROOT)): digest(path) for path in paths}
    parents = {}
    for key in ("parent_freeze", "study_freeze"):
        prior.source_hashes(ROOT / cfg[key], parents)
    data = dict(config=cfg, phase=phase, assets=assets, parents=parents,
                python=platform.python_version(), scipy=scipy.__version__)
    frozen = output / "freeze.json"
    if not frozen.exists():
        for relative in assets:
            destination = output / "source" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, destination)
        prior.save_json(frozen, data)
    assert load(frozen) == data
    assert all(digest(output / "source" / relative) == value for relative, value in assets.items())


def verify(output):
    frozen = load(output / "freeze.json")
    cfg, phase = frozen["config"], frozen["phase"]
    freeze(output, cfg, phase)
    manifest = load(output / "manifest.json")
    for name, expected in manifest["files"].items():
        assert digest(output / name) == expected, name
    rows = load(output / "openings.json.gz")
    assert [row["seed"] for row in rows] == list(prior.seed_range(cfg, phase))
    assert len(rows) == manifest["openings"]
    for row in rows:
        assert tuple(row["arms"]) == OPPONENTS
        for arm in row["arms"].values():
            pool = arm["night_pool"]
            assert tuple(arm["wins"]) == RECEIVERS and pool == sorted(set(pool))
            assert (decision_rng(row["seed"], 1, DRAW_PHASE).choice(pool) if pool else None) == arm["night_target"]
            assert arm["survives"] == bool(arm["pair"] and arm["night_target"] not in arm["pair"])
    assert summarize(rows, cfg) == load(output / "summary.json")
    spec, q = prior.setup(cfg)
    cases = cases_for(spec, q, rows, cfg)
    assert json.loads(json.dumps(cases)) == load(output / "cases.json.gz")
    assert manifest["cases"] == len(cases)
    print(f"Verified {len(rows)} matched openings and {len(cases)} saved cases", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("smoke", "freeze-only", "verify"):
        parser.add_argument(f"--{flag}", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    phase = "smoke" if args.smoke else "holdout"
    output = args.output or (DEFAULT_OUTPUT.with_name("v57_smoke") if args.smoke else DEFAULT_OUTPUT)
    if args.verify:
        verify(output)
        return
    if (output / "manifest.json").exists():
        parser.error(f"already completed: {output}")
    output.mkdir(parents=True, exist_ok=True)
    cfg = load(CONFIG)
    freeze(output, cfg, phase)
    if args.freeze_only:
        print(f"Frozen {phase} inputs in {output}", flush=True)
        return
    spec, q = prior.setup(cfg)
    seeds = prior.seed_range(cfg, phase)
    mode = cfg["night_two"]
    jobs = ((spec, q, mode, seeds[i:i+64]) for i in range(0, len(seeds), 64))
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for group in pool.map(batch, jobs):
            rows.extend(group)
            if len(rows) % 512 == 0 or len(rows) == len(seeds):
                print(f"Completed {len(rows)}/{len(seeds)} matched openings", flush=True)
    prior.save_gzip(output / "openings.json.gz", rows)
    prior.save_json(output / "summary.json", summarize(rows, cfg))
    cases = cases_for(spec, q, rows, cfg)
    prior.save_gzip(output / "cases.json.gz", cases)
    names = ("freeze.json", "summary.json", "openings.json.gz", "cases.json.gz")
    prior.save_json(output / "manifest.json", dict(
        files={name: digest(output / name) for name in names}, openings=len(rows), cases=len(cases)))
    verify(output)


if __name__ == "__main__":
    main()
