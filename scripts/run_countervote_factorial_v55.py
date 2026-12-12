"""Run all twelve countervote factorial arms under the v54 position policy."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import shutil

import scipy

import run_natural_countervotes_v54 as prior
from mafia_lab.countervote_factorial_v55 import CONTRASTS, FACTORS, FactorialCountervote
from mafia_lab.countervote_factorial_v55 import OPPONENTS, factorial_effects, receiver_gain
from mafia_lab.natural_countervote_metrics_v54 import ACTIVE_RECEIVERS, RECEIVERS, _contrast
from mafia_lab.natural_countervote_metrics_v54 import _describe_coverage
from mafia_lab.simulation import continue_game, opening

ROOT, WORKSHOP = prior.ROOT, prior.WORKSHOP
CONFIG, DEFAULT_OUTPUT = WORKSHOP / "experiment_v55.json", WORKSHOP / "results/v55"
load, digest = prior.load, prior.digest


class FactorialStudy(FactorialCountervote, prior.NaturalCountervotesAPI):
    def __init__(self, cooperation, relay, q, opponent, receiver, seed, mode):
        super().__init__(cooperation, relay, q, "original", receiver, seed, mode, (mode,))
        self.force_nomination, self.force_ballot = FACTORS[opponent]
        self.counter_plans = {}
        self.responses = []


def event_payload(events, day, kind, default=None):
    return next((event["payload"] for event in events
                 if event["day"] == day and event["event"] == kind), default)


def play(spec, q, seed, mode, opponent, receiver):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = FactorialStudy(cooperation, relay, q, opponent, receiver, seed, mode)
    initial = opening(rules, good, mafia, seed, api)
    outcome = continue_game(initial, good, mafia, seed, decision_api=api,
                            public_ballots=True, trace=True)
    events = outcome.transcript
    roles = [role.value for role in initial.roles]
    first_votes = event_payload(events, 1, "votes", {})
    votes = event_payload(events, 2, "votes", {})
    night = event_payload(events, 2, "night_death", {})
    assert night.get("victim") == api.targets.get(mode)
    prefix = []
    for event in events:
        if event["day"] == 2 and event["event"] == "votes":
            break
        prefix.append(event)
    reports = {event["payload"]["speaker"] for event in prefix
               if event["day"] == 2 and event["event"] == "message"
               and event["payload"]["kind"] == "report" and event["payload"]["context"] == "day"}
    if api.pair:
        assert sorted(roles[p] for p in api.pair) == ["mafia", "police"]
    assert len(api.counter_plans) == len(api.responses)
    for row in api.responses:
        assert roles[row["actor"]] == "mafia" and first_votes[row["actor"]] == row["target"]
        assert not api.force_nomination or row["nominated"]
    eligible = api.comparisons
    paired_roles = {p: roles[p] for p in api.pair}
    cue_shapes = {}
    for label, field in (("B", "ballot_only_challenges"), ("M", "bundled_challenges")):
        cue_shapes[label] = {key: 0 for key in ("neither", "both", "real_only", "fake_only")}
        for comparison in eligible:
            assert roles[comparison["player"]] == "civilian"
            assert votes[comparison["player"]] == comparison["target"]
            challenged = [paired_roles[p] for p, witnesses in comparison[field].items() if witnesses]
            shape = {(): "neither", ("mafia",): "fake_only", ("police",): "real_only"}
            cue_shapes[label]["both" if len(challenged) == 2 else shape[tuple(challenged)]] += 1
    true_source = next((p for p, role in paired_roles.items() if role == "police"), None)
    true_follows = sum(row["target"] == row["calls"][true_source] for row in eligible)
    exit_seat = event_payload(events, 2, "day_death", {}).get("victim")
    return dict(
        roles=roles, events=events, pair=list(api.entering_pair), returns=sorted(reports & set(api.pair)),
        survives=bool(api.pair), target=api.targets.get(mode), votes=votes,
        ballots={actor: target for actor, target in votes.items() if roles[actor] == "civilian"},
        responses=api.responses, comparisons=eligible, shapes=cue_shapes, true_follows=true_follows,
        win=outcome.good_win, exit=exit_seat, prefix=prior.hash_events(prefix),
        trace=prior.hash_events(events),
    )


def pack(games):
    neutral = games["neutral"]
    changed_counts = {}
    for receiver, game in games.items():
        assert game["prefix"] == neutral["prefix"]
        assert game["ballots"].keys() == neutral["ballots"].keys()
        if game["votes"] == neutral["votes"]:
            assert game["trace"] == neutral["trace"]
        changed_counts[receiver] = sum(target != neutral["ballots"][actor]
                                       for actor, target in game["ballots"].items())
    return dict(
        day1_pair=bool(neutral["pair"]), pair=neutral["pair"],
        survives=neutral["survives"], returns=neutral["returns"], target=neutral["target"],
        eligible=bool(neutral["comparisons"]), responses=neutral["responses"],
        triggered={r: any(c["source"] is not None for c in games[r]["comparisons"])
                   for r in ACTIVE_RECEIVERS},
        changed={r: changed_counts[r] > 0 for r in ACTIVE_RECEIVERS},
        changed_ballots={r: changed_counts[r] for r in ACTIVE_RECEIVERS},
        shapes=neutral["shapes"],
        follows={r: [g["true_follows"], len(g["comparisons"])] for r, g in games.items()},
        wins={r: g["win"] for r, g in games.items()},
        day2_exit={r: g["exit"] for r, g in games.items()},
        day2_exit_role={r: g["roles"][g["exit"]] if g["exit"] is not None else "none"
                        for r, g in games.items()},
        traces={r: g["trace"] for r, g in games.items()},
    )


def run_opening(spec, q, seed, mode, details=False):
    arms, replays = {}, {}
    for opponent in OPPONENTS:
        if opponent != "original" and not arms["original"]["responses"]:
            arms[opponent] = arms["original"]
            replays[opponent] = replays.get("original")
            continue
        neutral = play(spec, q, seed, mode, opponent, "neutral")
        games = {"neutral": neutral}
        for receiver in ACTIVE_RECEIVERS:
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


def sum_arm(arms, tail_alpha):
    eligible = [row for row in arms if row["survives"]]
    results = dict(
        coverage=_describe_coverage(arms),
        dual_reports=sum(len(row["returns"]) == 2 for row in arms),
        responses=dict(
            legal=sum(len(row["responses"]) for row in arms),
            nominations=sum(x["nominated"] for row in arms for x in row["responses"]),
            countervotes=sum(x["target"] == x["source"] for row in arms for x in row["responses"]),
            matching=sum(x["nominated"] and x["target"] == x["source"]
                         for row in arms for x in row["responses"]),
            overrides=sum(x["target"] != x["ordinary"] for row in arms for x in row["responses"]),
        ),
        all_wins={r: sum(row["wins"][r] for row in arms) for r in RECEIVERS},
        survivor_wins={r: sum(row["wins"][r] for row in eligible) for r in RECEIVERS},
        changed_ballots={r: sum(row["changed_ballots"][r] for row in arms) for r in ACTIVE_RECEIVERS},
        shapes={cue: dict(sum((Counter(row["shapes"][cue]) for row in arms), Counter()))
                for cue in ("B", "M")},
        follows={r: [sum(row["follows"][r][i] for row in arms) for i in (0, 1)] for r in RECEIVERS},
        day2_roles={r: dict(Counter(row["day2_exit_role"][r] for row in arms)) for r in RECEIVERS},
    )
    results["gains"], results["survivor_gains_pp"] = {}, {}
    for receiver in ACTIVE_RECEIVERS:
        values = [receiver_gain(row, receiver) for row in arms]
        assert all(delta == 0 or row["changed"][receiver] and row["survives"]
                   for delta, row in zip(values, arms, strict=True))
        results["gains"][receiver] = _contrast(values, 1, tail_alpha)
        results["survivor_gains_pp"][receiver] = 100 * sum(values) / len(eligible) if eligible else None
    return results


def summarize(rows, cfg):
    probability_count = 2 * (len(OPPONENTS) + sum(sum(map(abs, coefs))
                                                 for coefs in CONTRASTS.values())) * len(ACTIVE_RECEIVERS)
    tail_alpha = 0.05 / (2 * probability_count)
    common = [row for row in rows if all(arm["survives"] for arm in row["arms"].values())
              and len({tuple(arm["pair"]) for arm in row["arms"].values()}) == 1]
    effects = factorial_effects(rows, tail_alpha)
    margin = cfg["practical_margin_pp"] / 100
    return dict(
        n=len(rows), probability_count=probability_count, tail_alpha=tail_alpha,
        arms={a: sum_arm([row["arms"][a] for row in rows], tail_alpha) for a in OPPONENTS},
        same_pair_all_survive=len(common),
        factorial=effects, common_survivor_factorial=factorial_effects(common),
        practical_margin_pp=cfg["practical_margin_pp"],
        ballot_vs_combined_equivalent={
            r: all(abs(bound) < margin for bound in effects[r]["nomination_with_ballot"]["ci_simultaneous"])
            for r in ACTIVE_RECEIVERS},
    )


def select_cases(rows):
    # Keep the first occurrence of each mechanism, independent of its frequency.
    criteria = {
        "ballot_removes_B_gain": lambda a: a["original"]["wins"]["ballot_only"] > a["original"]["wins"]["neutral"]
        and receiver_gain(a["ballot"], "ballot_only") == receiver_gain(a["combined"], "ballot_only") == 0,
        "nomination_completes_unforced_vote": lambda a: any(
            x["nominated"] and x["target"] == x["source"]
            and any(y["actor"] == x["actor"] and y["source"] == x["source"] and not y["nominated"]
                    and y["target"] == y["source"] for y in a["original"]["responses"])
            for x in a["nomination"]["responses"]) and a["nomination"]["survives"],
        "nomination_with_ballot_changes_M_exile": lambda a: (
            a["ballot"]["survives"] and a["combined"]["survives"]
            and a["ballot"]["day2_exit"]["challenge"] != a["combined"]["day2_exit"]["challenge"]
            and a["ballot"]["day2_exit"]["neutral"] == a["combined"]["day2_exit"]["neutral"]),
    }
    for label, predicate in criteria.items():
        match = next((row for row in rows if predicate(row["arms"])), None)
        if match is not None:
            yield label, match


def cases_for(spec, q, rows, mode):
    cases = {}
    for label, row in select_cases(rows):
        recovered, games = run_opening(spec, q, row["seed"], mode, details=True)
        assert recovered == row
        cases[label] = dict(seed=row["seed"], games=games)
    return cases


def freeze(output, cfg, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v55.md", Path(__file__).resolve(),
             ROOT / "mafia_lab/countervote_factorial_v55.py",
             ROOT / "tests/test_countervote_factorial_v55.py"]
    assets = {str(path.relative_to(ROOT)): digest(path) for path in paths}
    parents = {}
    for key in ("parent_freeze", "study_freeze"):
        prior.source_hashes(ROOT / cfg[key], parents)
    data = dict(config=cfg, phase=phase, assets=assets, parents=parents,
                python=platform.python_version(), scipy=scipy.__version__)
    frozen = output / "freeze.json"
    if not frozen.exists():
        for relative in assets:
            archived = output / "source" / relative
            archived.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, archived)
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
    assert summarize(rows, cfg) == load(output / "summary.json")
    spec, q = prior.setup(cfg)
    cases = cases_for(spec, q, rows, cfg["night_two"])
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
    output = args.output or (DEFAULT_OUTPUT.with_name("v55_smoke") if args.smoke else DEFAULT_OUTPUT)
    if args.verify:
        verify(output)
        return
    if (output / "manifest.json").exists():
        parser.error(f"already completed: {output}")
    output.mkdir(parents=True, exist_ok=True)
    cfg = load(CONFIG)
    freeze(output, cfg, phase)
    if args.freeze_only:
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
    cases = cases_for(spec, q, rows, mode)
    prior.save_gzip(output / "cases.json.gz", cases)
    names = ("freeze.json", "summary.json", "openings.json.gz", "cases.json.gz")
    prior.save_json(output / "manifest.json", dict(
        files={name: digest(output / name) for name in names}, openings=len(rows), cases=len(cases)))
    verify(output)


if __name__ == "__main__":
    main()
