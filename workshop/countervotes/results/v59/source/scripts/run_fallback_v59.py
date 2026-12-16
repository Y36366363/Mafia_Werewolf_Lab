"""Paired intervention on civilian Day 2 double-challenge votes."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import shutil

import scipy

import run_nomination_receiver_v56 as position
import run_uniform_countervotes_v57 as uniform
from mafia_lab.countervote_statistics_v51 import _contrast
from mafia_lab.engine import Role
from mafia_lab.hit_candidates_v37 import explain
from mafia_lab.simulation import continue_game, decision_rng, opening

ROOT, WORKSHOP, prior = position.ROOT, position.WORKSHOP, position.prior
load, digest, event_payload = position.load, position.digest, uniform.event_payload
CONFIG = WORKSHOP / "experiment_v59.json"
DEFAULT_OUTPUT = WORKSHOP / "results/v59"


def coin(seed, actor):
    return decision_rng(seed, 2, "v59_individual_fallback", actor).randrange(2)


class IndividualFallback:
    randomize = False

    def vote(self, obs, policy, rng, candidates=None):
        before = len(self.comparisons)
        ordinary = super().vote(obs, policy, rng, candidates)
        if len(self.comparisons) == before:
            return ordinary
        row = self.comparisons[-1]
        if not all(row["bundled_challenges"][p] for p in self.pair):
            return ordinary
        assert obs.day == 2 and candidates is None and obs.role == Role.CIVILIAN
        assert ordinary == row["baseline"] and row["source"] is None
        info = explain(obs, policy, retain=True)
        calls = [row["calls"][s] for s in sorted(self.pair)]
        assert len(set(calls)) == 2 and not info["known_bad"]
        assert all(t in info["legal"] and t not in info["known_good"] for t in calls)
        row["double"] = True
        if not self.randomize:
            return ordinary
        index = coin(self.seed, obs.player)
        target = calls[index]
        row.update(draw=index, target=target)
        self.pilot_ballots[-1]["target"] = target
        return target


class Position(IndividualFallback, position.Study):
    pass


class Uniform(IndividualFallback, uniform.UniformStudy):
    pass


def play(spec, q, seed, night, opponent, randomize):
    rules, good, (_, mafia, cooperation, relay) = spec
    cls = {"position": Position, "uniform": Uniform}[night]
    api = cls(cooperation, relay, q, opponent, "challenge", seed, night)
    api.randomize = randomize
    initial = opening(rules, good, mafia, seed, api)
    outcome = continue_game(initial, good, mafia, seed, decision_api=api,
                            public_ballots=True, trace=True)
    events = outcome.transcript
    roles = [r.value for r in initial.roles]
    victim = event_payload(events, 2, "night_death", {}).get("victim")
    if night == "position":
        assert victim == api.targets.get(night)
    elif api.night_two_pool:
        assert victim == decision_rng(seed, 1, uniform.DRAW_PHASE).choice(api.night_two_pool)
    assert bool(api.pair) == bool(api.entering_pair and victim not in api.entering_pair)
    prefix = []
    for event in events:
        if event["day"] == 2 and event["event"] == "votes":
            break
        prefix.append(event)
    votes = event_payload(events, 2, "votes", {})
    ballots = {p: t for p, t in votes.items() if roles[p] == "civilian"}
    assert all(ballots[row["player"]] == row["target"] for row in api.comparisons)
    doubles = [row for row in api.comparisons if row.get("double")]
    calls = [doubles[0]["calls"][s] for s in sorted(api.pair)] if doubles else []
    assert all([row["calls"][s] for s in sorted(api.pair)] == calls for row in doubles)
    exile = event_payload(events, 2, "day_death", {}).get("victim")
    return dict(roles=roles, events=events, comparisons=api.comparisons, pair=list(api.pair),
                victim=victim, eligible=[row["player"] for row in doubles], calls=calls,
                ballots=ballots, pk=event_payload(events, 2, "pk_votes") is not None,
                exit=exile, exit_role=roles[exile] if exile is not None else "none",
                win=outcome.good_win, prefix=prior.hash_events(prefix), trace=prior.hash_events(events))


def pack(old, new):
    assert old["prefix"] == new["prefix"] and old["ballots"].keys() == new["ballots"].keys()
    assert old["calls"] == new["calls"]
    affected = bool(old["eligible"])
    if not affected or old["ballots"] == new["ballots"]:
        assert old["trace"] == new["trace"]
    row = dict(pair=old["pair"], victim=old["victim"], calls=old["calls"],
               comparisons=len(old["comparisons"]), prefix=old["prefix"])
    for key, game in (("M0", old), ("M1", new)):
        row[key] = {k: game[k] for k in ("win", "exit", "exit_role", "trace", "pk")}
        if affected:
            row[key]["eligible"] = game["eligible"]
            row[key]["ballots"] = list(map(list, game["ballots"].items()))
    return row


def run_opening(spec, q, seed, cfg, details=False):
    blocks, cases = {}, {}
    for night in cfg["night_policies"]:
        blocks[night], cases[night] = {}, {}
        for opponent in cfg["opponents"]:
            old = play(spec, q, seed, night, opponent, False)
            # The paths coincide until the first eligible double challenge.
            new = play(spec, q, seed, night, opponent, True) if old["eligible"] or details else old
            blocks[night][opponent] = pack(old, new)
            if details:
                cases[night][opponent] = dict(M0=old, M1=new)
    row = dict(seed=seed, blocks=blocks)
    return (row, cases) if details else row


def batch(job):
    spec, q, cfg, seeds = job
    return [run_opening(spec, q, seed, cfg) for seed in seeds]


def split(game, calls, all_civilians=False):
    ballots = dict(game["ballots"])
    voters = ballots if all_civilians else game["eligible"]
    return set(calls).issubset({ballots[p] for p in voters})


def process(arms):
    active = [a for a in arms if a["calls"]]
    changes = []
    for arm in active:
        old, new = (dict(arm[k]["ballots"]) for k in ("M0", "M1"))
        changes.append(sum(v != new[p] for p, v in old.items()))
    stats = dict(returned=sum(bool(a["pair"]) for a in arms),
                 comparable=sum(bool(a["comparisons"]) for a in arms),
                 double=len(active), changed_openings=sum(bool(n) for n in changes),
                 changed_ballots=sum(changes),
                 eligibility_changes=sum(a["M0"]["eligible"] != a["M1"]["eligible"] for a in active),
                 changed_exits=sum(a["M0"]["exit"] != a["M1"]["exit"] for a in active))
    for key in ("M0", "M1"):
        stats[key] = dict(
            wins=sum(a[key]["win"] for a in arms),
            affected_wins=sum(a[key]["win"] for a in active),
            voters=sum(len(a[key]["eligible"]) for a in active),
            multiple=sum(len(a[key]["eligible"]) >= 2 for a in active),
            splits=sum(split(a[key], a["calls"]) for a in active),
            all_civilian_splits=sum(split(a[key], a["calls"], True) for a in active),
            pk=sum(a[key]["pk"] for a in active),
            exits=dict(Counter(a[key]["exit_role"] for a in active)),
        )
    stats["split_transitions"] = dict(Counter(
        f"{int(split(a['M0'], a['calls']))}->{int(split(a['M1'], a['calls']))}" for a in active))
    return stats


def gain(arm):
    return arm["M1"]["win"] - arm["M0"]["win"]


def summarize(rows, cfg):
    tail_count = 16
    alpha = (1 - cfg["confidence"]) / (2 * tail_count)
    blocks = {}
    for night in cfg["night_policies"]:
        arms = {name: [r["blocks"][night][name] for r in rows] for name in cfg["opponents"]}
        delta = {name: [gain(a) for a in values] for name, values in arms.items()}
        interaction = [c - b for c, b in zip(delta["combined"], delta["ballot"], strict=True)]
        effects = {"g_" + name: _contrast(values, 1, alpha) for name, values in delta.items()}
        effects["D"] = _contrast(interaction, 2, alpha)
        blocks[night] = dict(process={name: process(values) for name, values in arms.items()},
                             effects=effects, improved=all(effects[k]["ci_simultaneous"][0] > 0
                                                         for k in cfg["primary"]))
    return dict(n=len(rows), logical_outcomes=len(rows) * 8, tail_probabilities=tail_count,
                confidence=cfg["confidence"], blocks=blocks)


def cases_for(spec, q, rows, cfg):
    cases = {}
    for night in cfg["night_policies"]:
        for label, opponent in (("gain", "combined"), ("loss", "combined"),
                                ("affected", "ballot"), ("control", "combined")):
            for row in rows:
                arm = row["blocks"][night][opponent]
                if label in ("gain", "loss"):
                    wanted = 1 if label == "gain" else -1
                    if gain(arm) != wanted or not split(arm["M1"], arm["calls"]):
                        continue
                elif bool(arm["calls"]) != (label == "affected"):
                    continue
                recovered, games = run_opening(spec, q, row["seed"], cfg, details=True)
                assert recovered == row
                cases[night + "_" + label] = dict(seed=row["seed"], opponent=opponent,
                                                  games=games[night][opponent])
                break
    return cases


def freeze(output, cfg, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v59.md", Path(__file__).resolve(),
             ROOT / "tests/test_fallback_v59.py"]
    assets = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    parents = {}
    for name in ("parent_freeze", "position_freeze", "study_freeze"):
        prior.source_hashes(ROOT / cfg[name], parents)
    data = dict(config=cfg, phase=phase, assets=assets, parents=parents,
                python=platform.python_version(), scipy=scipy.__version__)
    path = output / "freeze.json"
    if not path.exists():
        for relative in assets:
            copy = output / "source" / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, copy)
        prior.save_json(path, data)
    assert load(path) == data
    assert all(digest(output / "source" / p) == value for p, value in assets.items())


def verify(output):
    frozen = load(output / "freeze.json")
    cfg, phase = frozen["config"], frozen["phase"]
    freeze(output, cfg, phase)
    manifest = load(output / "manifest.json")
    for name, expected in manifest["files"].items():
        assert digest(output / name) == expected, name
    rows = load(output / "openings.json.gz")
    assert [r["seed"] for r in rows] == list(prior.seed_range(cfg, phase))
    assert len(rows) == manifest["openings"]
    for row in rows:
        assert list(row["blocks"]) == cfg["night_policies"]
        for block in row["blocks"].values():
            assert list(block) == cfg["opponents"]
            for arm in block.values():
                if not arm["calls"]:
                    assert arm["M0"] == arm["M1"]
                    continue
                assert len(set(arm["calls"])) == 2
                new = arm["M1"]
                votes = dict(new["ballots"])
                assert new["eligible"] and arm["M0"]["eligible"]
                for p in new["eligible"]:
                    assert votes[p] == arm["calls"][coin(row["seed"], p)]
    assert summarize(rows, cfg) == load(output / "summary.json")
    spec, q = prior.setup(cfg)
    cases = cases_for(spec, q, rows, cfg)
    assert json.loads(json.dumps(cases)) == load(output / "cases.json.gz")
    assert manifest["cases"] == len(cases)
    print(f"Verified {len(rows)} matched openings and {len(cases)} saved cases", flush=True)


def main():
    if not __debug__:
        raise SystemExit("Run without -O to retain validation checks.")
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("smoke", "freeze-only", "verify"):
        parser.add_argument(f"--{flag}", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    phase = "smoke" if args.smoke else "holdout"
    output = args.output or (DEFAULT_OUTPUT.with_name("v59_smoke") if args.smoke else DEFAULT_OUTPUT)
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
    jobs = ((spec, q, cfg, seeds[i:i+64]) for i in range(0, len(seeds), 64))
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
