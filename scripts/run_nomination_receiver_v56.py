"""Complete the civilian receiver matrix on independent Position openings."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import shutil

import scipy

import run_countervote_factorial_v55 as previous
from mafia_lab.countervote_statistics_v51 import _contrast
from mafia_lab.nomination_receiver_v56 import NominationReceiver
from mafia_lab.simulation import continue_game, opening

ROOT, WORKSHOP, prior = previous.ROOT, previous.WORKSHOP, previous.prior
load, digest, OPPONENTS = previous.load, previous.digest, previous.OPPONENTS
CONFIG, DEFAULT_OUTPUT = WORKSHOP / "experiment_v56.json", WORKSHOP / "results/v56"
RECEIVERS = ("neutral", "ballot_only", "nomination_only", "challenge")
CUES = {
    "B": "ballot_only_challenges",
    "P": "nomination_only_challenges",
    "M": "bundled_challenges",
}
SECONDARY = {
    "B_minus_N": ("ballot_only", "neutral"),
    "P_minus_N": ("nomination_only", "neutral"),
    "M_minus_N": ("challenge", "neutral"),
    "M_minus_P": ("challenge", "nomination_only"),
}


class Study(NominationReceiver, previous.FactorialStudy):
    def __init__(self, cooperation, relay, q, opponent, receiver, seed, mode):
        inherited = "neutral" if receiver == "nomination_only" else receiver
        super().__init__(cooperation, relay, q, opponent, inherited, seed, mode)
        self.cue_receiver = receiver


def play(spec, q, seed, mode, opponent, receiver):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = Study(cooperation, relay, q, opponent, receiver, seed, mode)
    initial = opening(rules, good, mafia, seed, api)
    outcome = continue_game(initial, good, mafia, seed, decision_api=api,
                            public_ballots=True, trace=True)
    events = outcome.transcript
    roles = [role.value for role in initial.roles]
    first_votes = previous.event_payload(events, 1, "votes", {})
    votes = previous.event_payload(events, 2, "votes", {})
    night = previous.event_payload(events, 2, "night_death", {})
    assert night.get("victim") == api.targets.get(mode)
    prefix = []
    for event in events:
        if event["day"] == 2 and event["event"] == "votes":
            break
        prefix.append(event)
    reports = {event["payload"]["speaker"] for event in prefix
               if event["day"] == 2 and event["event"] == "message"
               and event["payload"]["kind"] == "report" and event["payload"]["context"] == "day"}
    pair = api.pair
    if pair:
        assert sorted(roles[p] for p in pair) == ["mafia", "police"]
    assert len(api.counter_plans) == len(api.responses)
    for row in api.responses:
        assert roles[row["actor"]] == "mafia" and first_votes[row["actor"]] == row["target"]
        assert not api.force_nomination or row["nominated"]
    civilians = {actor: target for actor, target in votes.items() if roles[actor] == "civilian"}
    comparisons = api.comparisons
    assert all(civilians[row["player"]] == row["target"] for row in comparisons)
    exit_seat = previous.event_payload(events, 2, "day_death", {}).get("victim")
    return dict(
        roles=roles, events=events, pair=list(api.entering_pair), returns=sorted(reports & set(pair)),
        survives=bool(pair), night_target=night.get("victim"), votes=votes, ballots=civilians,
        responses=api.responses, comparisons=comparisons, win=outcome.good_win,
        exit=exit_seat, prefix=prior.hash_events(prefix), trace=prior.hash_events(events),
    )


def evidence_counts(neutral):
    shapes, witnesses = {}, {}
    roles = neutral["roles"]
    for label, field in CUES.items():
        shapes[label] = Counter(neither=0, both=0, real_only=0, fake_only=0)
        for row in neutral["comparisons"]:
            challenged = [roles[p] for p, players in row[field].items() if players]
            shape = {(): "neither", ("police",): "real_only", ("mafia",): "fake_only"}
            shapes[label]["both" if len(challenged) == 2 else shape[tuple(challenged)]] += 1
        witnesses[label] = Counter(police=0, mafia=0, civilian=0)
        if neutral["comparisons"]:
            for players in neutral["comparisons"][0][field].values():
                witnesses[label].update(roles[actor] for actor in players)
    return shapes, witnesses


def pack(games):
    neutral = games["neutral"]
    changes = {}
    for receiver, game in games.items():
        assert game["prefix"] == neutral["prefix"]
        assert game["ballots"].keys() == neutral["ballots"].keys()
        if game["votes"] == neutral["votes"]:
            assert game["trace"] == neutral["trace"]
        changes[receiver] = sum(vote != neutral["ballots"][actor]
                                for actor, vote in game["ballots"].items())
        assert changes[receiver] or game["trace"] == neutral["trace"]
    shapes, witnesses = evidence_counts(neutral)
    return dict(
        pair=neutral["pair"], returns=neutral["returns"], survives=neutral["survives"],
        night_target=neutral["night_target"], eligible=len(neutral["comparisons"]),
        responses=neutral["responses"], changed_ballots=changes, shapes=shapes, witnesses=witnesses,
        wins={r: g["win"] for r, g in games.items()},
        exits={r: g["exit"] for r, g in games.items()},
        exit_roles={r: g["roles"][g["exit"]] if g["exit"] is not None else "none"
                    for r, g in games.items()},
        traces={r: g["trace"] for r, g in games.items()},
    )


def run_opening(spec, q, seed, mode, details=False):
    arms, replays = {}, {}
    for opponent in OPPONENTS:
        if opponent != "original" and not arms["original"]["responses"]:
            # Neither forced action can change the path before its first opportunity.
            arms[opponent] = arms["original"]
            if details:
                replays[opponent] = replays["original"]
            continue
        neutral = play(spec, q, seed, mode, opponent, "neutral")
        games = {"neutral": neutral}
        for receiver in RECEIVERS[1:]:
            games[receiver] = (play(spec, q, seed, mode, opponent, receiver)
                               if neutral["comparisons"] else neutral)
        arms[opponent] = pack(games)
        if details:
            replays[opponent] = games
    row = dict(seed=seed, arms=arms)
    return (row, replays) if details else row


def batch(job):
    spec, q, mode, seeds = job
    return [run_opening(spec, q, seed, mode) for seed in seeds]


def interaction(arms, comparison):
    first, second, receiver = (comparison[key] for key in ("first", "second", "comparison"))
    return ((arms[first]["wins"]["challenge"] - arms[first]["wins"][receiver])
            - (arms[second]["wins"]["challenge"] - arms[second]["wins"][receiver]))


def summarize_arm(group, tail, margin):
    returned = [g for g in group if g["survives"]]
    effects = {
        name: _contrast([g["wins"][a] - g["wins"][b] for g in group], 1, tail)
        for name, (a, b) in SECONDARY.items()
    }
    witnesses = {}
    shapes = {}
    for cue in CUES:
        for source, field, keys in ((witnesses, "witnesses", ("police", "mafia", "civilian")),
                                    (shapes, "shapes", ("neither", "both", "real_only", "fake_only"))):
            source[cue] = {key: sum(g[field][cue][key] for g in group) for key in keys}
    return dict(
        day1_pairs=sum(bool(g["pair"]) for g in group),
        dual_reports=sum(len(g["returns"]) == 2 for g in group),
        eligible_openings=sum(bool(g["eligible"]) for g in group),
        eligible_ballots=sum(g["eligible"] for g in group),
        wins={r: sum(g["wins"][r] for g in group) for r in RECEIVERS},
        survival_n=len(returned),
        survivor_effects_pp={
            name: 100 * sum(g["wins"][a] - g["wins"][b] for g in returned) / len(returned)
            if returned else None for name, (a, b) in SECONDARY.items()},
        changed_openings={r: sum(bool(g["changed_ballots"][r]) for g in group) for r in RECEIVERS[1:]},
        changed_ballots={r: sum(g["changed_ballots"][r] for g in group) for r in RECEIVERS[1:]},
        shapes=shapes, witnesses=witnesses,
        day2_exit_roles={r: dict(Counter(g["exit_roles"][r] for g in group)) for r in RECEIVERS},
        effects=effects,
        M_and_P_equivalent=all(abs(bound) < margin for bound in effects["M_minus_P"]["ci_simultaneous"]),
    )


def summarize(rows, cfg):
    alpha = 1 - cfg["confidence"]
    main_tails = 4 * len(cfg["primary"])
    secondary_tails = 2 * len(OPPONENTS) * len(SECONDARY)
    primary = {}
    for name, comparison in cfg["primary"].items():
        assert comparison["direction"] == "positive"
        estimate = _contrast([interaction(r["arms"], comparison) for r in rows],
                             2, alpha / (2 * main_tails))
        primary[name] = dict(estimate, positive=estimate["ci_simultaneous"][0] > 0)
    common = sum(all(g["survives"] for g in r["arms"].values())
                 and len({tuple(g["pair"]) for g in r["arms"].values()}) == 1 for r in rows)
    margin = cfg["secondary_equivalence_margin_pp"] / 100
    return dict(
        n=len(rows), logical_outcomes=len(rows) * len(OPPONENTS) * len(RECEIVERS), confidence=cfg["confidence"],
        primary_tail_probabilities=main_tails, secondary_tail_probabilities=secondary_tails,
        primary=primary, same_pair_all_survive=common,
        secondary_equivalence_margin_pp=cfg["secondary_equivalence_margin_pp"],
        arms={o: summarize_arm([r["arms"][o] for r in rows], alpha / (2 * secondary_tails), margin)
              for o in OPPONENTS},
    )


def cases_for(spec, q, rows, cfg):
    def nomination_changes_exile(arms):
        baseline, altered = arms["original"], arms["nomination"]
        return (baseline["survives"] and altered["survives"]
                and baseline["pair"] == altered["pair"]
                and baseline["exits"]["nomination_only"] != altered["exits"]["nomination_only"]
                and baseline["exits"]["challenge"] == altered["exits"]["challenge"])
    criteria = {
        "positive_delta_B": lambda arms: interaction(arms, cfg["primary"]["delta_B"]) > 0,
        "positive_delta_P": lambda arms: interaction(arms, cfg["primary"]["delta_P"]) > 0,
        "nomination_changes_P_exile": nomination_changes_exile,
    }
    cases = {}
    for name, select in criteria.items():
        example = next((r for r in rows if select(r["arms"])), None)
        if example is not None:
            seed = example["seed"]
            recovered, games = run_opening(spec, q, seed, cfg["night_two"], details=True)
            assert recovered == example
            cases[name] = dict(seed=seed, games=games)
    return cases


def freeze(output, cfg, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v56.md", Path(__file__).resolve(),
             ROOT / "mafia_lab/nomination_receiver_v56.py",
             ROOT / "tests/test_nomination_receiver_v56.py"]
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
    assert all(tuple(row["arms"]) == OPPONENTS and
               all(tuple(arm["wins"]) == RECEIVERS for arm in row["arms"].values()) for row in rows)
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
    output = args.output or (DEFAULT_OUTPUT.with_name("v56_smoke") if args.smoke else DEFAULT_OUTPUT)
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
