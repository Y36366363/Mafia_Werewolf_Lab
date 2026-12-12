"""Replay v51 and audit day-by-day casualties and terminal survivors."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import platform
import shutil
from statistics import mean

from run_corroborated_hit_v44 import ROOT, digest, save_gzip, save_json
from run_countervote_components_v51 import OPPONENTS, load_study
from verify_countervote_components_v51 import verify as verify_v51
from mafia_lab.continuation_forensics_v38 import daily_counts
from mafia_lab.countervote_components_v51 import CountervoteComponentsAPI
from mafia_lab.police_execution_experiment_v26 import hash_events
from mafia_lab.simulation import continue_game, opening


WORKSHOP = ROOT / "workshop/countervotes"
V51 = WORKSHOP / "results/v51"
OUTPUT = WORKSHOP / "results/v53"
PROTOCOL = WORKSHOP / "protocol_v53.md"
ROLES = ("police", "mafia", "civilian")


def read_gzip(path):
    with gzip.open(path, "rt") as handle:
        return json.load(handle)


def replay(spec, q, setup, row):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = CountervoteComponentsAPI(cooperation, relay, q, *setup)
    initial = opening(rules, good, mafia, row["seed"], api)
    outcome = continue_game(initial, good, mafia, row["seed"], trace=True,
                            decision_api=api, public_ballots=True)
    events = outcome.transcript
    roles = [role.value for role in initial.roles]
    assert hash_events(events) == row["trace"]
    assert hash_events((initial.roles, initial.deaths, initial.investigations)) == row["opening"]
    assert outcome.good_win == row["win"] and list(api.pair) == row["pair"]
    days = daily_counts(roles, api.nights, events, outcome.good_win)
    assert len(days) == outcome.nights
    assert len(roles) - sum(days[-1]["end"].values()) == outcome.deaths
    assert days[1]["night_victim"] == row["night"]["victim"]
    assert days[1]["day_exile"] == row["exit"]
    assert (roles[row["exit"]] if row["exit"] is not None else "none") == row["role"]
    assert all(days[event["day"]-1]["night_victim"] == event["payload"]["victim"]
               for event in events if event["event"] == "night_death")
    return roles, dict(win=outcome.good_win, days=days)


def batch(job):
    spec, q, config, groups = job
    paths = []
    for group in groups:
        reference = group["original_neutral"]
        paths_by_arm = {}
        for name, setup in config["arms"].items():
            roles, path = replay(spec, q, setup, group[name])
            paths_by_arm[name] = path
        paths.append(dict(seed=reference["seed"], roles=roles, pair=reference["pair"],
                          arms=paths_by_arm))
    return paths


def seats(row, path, day):
    target = path["days"][day-1]["day_exile"]
    return (target, row["roles"][target]) if target is not None else (None, "none")


def describe_arm(paths, name):
    states = [row["arms"][name] for row in paths]
    calendar = {}
    for day in range(1, max(len(p["days"]) for p in states)+1):
        reached = [(row, path) for row, path in zip(paths, states, strict=True) if len(path["days"]) >= day]
        voted = [(row, path) for row, path in reached if path["days"][day-1]["day_played"]]
        exiles = Counter(seats(row, path, day)[1] for row, path in voted)
        all_starts_cumulative = sum(
            row["roles"][d["day_exile"]] == "mafia"
            for row, path in zip(paths, states, strict=True) for d in path["days"][:day]
            if d["day_exile"] is not None
        )
        calendar[str(day)] = dict(
            night_reached=len(reached), first_ballot=len(voted), exiles=dict(exiles),
            town_end_if_night_reached={r: mean(p["days"][day-1]["end"][r] for _, p in reached)
                                       for r in ROLES},
            cumulative_mafia_exiles_per_opening=all_starts_cumulative/len(paths))
    wins = Counter(p["days"][-1]["end"]["police"] for p in states if p["win"])
    losses = Counter(p["days"][-1]["end"]["mafia"] for p in states if not p["win"])
    return dict(days=calendar, town_wins_by_police_left=dict(wins),
                mafia_wins_by_mafia_left=dict(losses))


def describe_pair(paths, opponent):
    both_lost_differences = Counter()
    switches = []
    for row in paths:
        ballot = row["arms"][f"{opponent}_ballot_only"]
        bundled = row["arms"][f"{opponent}_challenge"]
        if ballot["win"] or bundled["win"]:
            continue
        before = bundled["days"][-1]["end"]["mafia"]
        after = ballot["days"][-1]["end"]["mafia"]
        both_lost_differences[after-before] += 1
        spared, role = seats(row, bundled, 2)
        if role == "police" and seats(row, ballot, 2)[1] == "mafia":
            switches.append((row, ballot, bundled, spared))
    details = {
        "n": len(switches),
        "spared_officer_killed_night_3": sum(len(a["days"]) >= 3 and a["days"][2]["night_victim"] == victim
                                             for _, a, _, victim in switches),
        "spared_officer_is_original_claimant": sum(victim in row["pair"] for row, _, _, victim in switches),
        "day_3_end_police_ballot_minus_bundled": Counter(
            a["days"][2]["end"]["police"]-b["days"][2]["end"]["police"] for _, a, b, _ in switches
            if min(len(a["days"]),len(b["days"])) >= 3),
        "day_3_reached_in_both": sum(min(len(a["days"]),len(b["days"])) >= 3 for _, a, b, _ in switches),
        "terminal_mafia_ballot_minus_bundled": Counter(
            a["days"][-1]["end"]["mafia"]-b["days"][-1]["end"]["mafia"] for _, a, b, _ in switches),
        "next_night_kill_role_bundled": Counter(
            row["roles"][b["days"][2]["night_victim"]] for row, _, b, _ in switches if len(b["days"]) >= 3),
    }
    return dict(both_town_losses_terminal_mafia_ballot_minus_bundled=both_lost_differences,
                day_2_police_to_mafia_exile_both_town_losses=details)


def summarize(paths, names):
    return dict(n=len(paths), games=len(paths)*len(names),
                arms={name: describe_arm(paths, name) for name in names},
                pairs={opponent: describe_pair(paths, opponent) for opponent in OPPONENTS})


def frozen_inputs():
    return dict(
        parent={f.relative_to(ROOT).as_posix(): digest(f) for f in
                (V51 / "freeze.json", V51 / "manifest.json", V51 / "pairs.json.gz")},
        assets={f.relative_to(ROOT).as_posix(): digest(f) for f in (Path(__file__).resolve(), PROTOCOL)},
        python=platform.python_version())


def verify(output):
    manifest = json.loads((output / "manifest.json").read_text())
    assert all(digest(output / filename) == expected for filename, expected in manifest["files"].items())
    freeze = json.loads((output / "freeze.json").read_text())
    current = frozen_inputs()
    assert freeze["assets"] == current["assets"] and freeze["parent"] == current["parent"]
    assert all(digest(output / "source" / relative) == value for relative, value in freeze["assets"].items())
    paths = read_gzip(output / "paths.json.gz")
    archived = read_gzip(V51 / "pairs.json.gz")
    names = tuple(archived[0])
    for row, group in zip(paths, archived, strict=True):
        assert list(row["arms"]) == list(names)
        for name, path in row["arms"].items():
            assert (row["seed"], row["pair"], path["win"]) == (group[name]["seed"], group[name]["pair"], group[name]["win"])
            assert seats(row, path, 2) == (group[name]["exit"], group[name]["role"])
    summary = summarize(paths, names)
    assert json.loads(json.dumps(summary)) == json.loads((output / "summary.json").read_text())
    assert manifest["games_replayed"] == summary["games"]
    print(f"Verified {summary['n']} matched openings and {summary['games']} path records.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
        return

    verify_v51(V51)
    config = json.loads((V51 / "freeze.json").read_text())["config"]
    spec, q = load_study(config)
    archived = read_gzip(V51 / "pairs.json.gz")
    args.output.mkdir(parents=True)
    freeze = frozen_inputs()
    for relative in freeze["assets"]:
        copied = args.output / "source" / relative
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, copied)
    save_json(args.output / "freeze.json", freeze)
    jobs = [(spec, q, config, archived[i:i+32]) for i in range(0, len(archived), 32)]
    paths = []
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for batch_paths in executor.map(batch, jobs):
            paths.extend(batch_paths)
            if len(paths) % 512 == 0:
                print(f"Replayed {len(paths)} matched openings.", flush=True)
    save_gzip(args.output / "paths.json.gz", paths)
    summary = summarize(paths, tuple(config["arms"]))
    save_json(args.output / "summary.json", summary)
    save_json(args.output / "manifest.json", dict(
        games_replayed=summary["games"],
        files={f.name: digest(f) for f in sorted(args.output.iterdir()) if f.is_file()}))
    verify(args.output)


if __name__ == "__main__":
    main()
