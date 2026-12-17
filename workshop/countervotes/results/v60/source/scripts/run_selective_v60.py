"""Compare selective and unconditional fallback on the same complete openings."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import shutil

import scipy

import run_fallback_v59 as base
from mafia_lab.countervote_statistics_v51 import _binomial_bounds, _contrast
from mafia_lab.simulation import continue_game, opening

ROOT, WORKSHOP, prior = base.ROOT, base.WORKSHOP, base.prior
load, digest = base.load, base.digest
CONFIG = WORKSHOP / "experiment_v60.json"
DEFAULT_OUTPUT = WORKSHOP / "results/v60"


def selective_draw(ordinary, calls, seed, player):
    if ordinary not in calls:
        return None
    return base.coin(seed, player)


class Selective:
    def vote(self, obs, policy, rng, candidates=None):
        before = len(self.comparisons)
        # Evaluate the inherited M0 policy here on this player's current observation.
        ordinary = super().vote(obs, policy, rng, candidates)
        if len(self.comparisons) == before or not self.comparisons[-1].get("double"):
            return ordinary
        row = self.comparisons[-1]
        calls = [row["calls"][s] for s in sorted(self.pair)]
        draw = selective_draw(ordinary, calls, self.seed, obs.player)
        visible = [[e.player, e.ballots[0][1]] for e in obs.public_events
                   if e.kind == "live_vote" and e.day == 2]
        target = ordinary if draw is None else calls[draw]
        row.update(draw=draw, visible=visible, target=target)
        self.pilot_ballots[-1]["target"] = target
        return target


class Position(Selective, base.Position):
    pass


class Uniform(Selective, base.Uniform):
    pass


def play_selective(spec, q, seed, night, opponent):
    rules, good, (_, mafia, cooperation, relay) = spec
    cls = {"position": Position, "uniform": Uniform}[night]
    api = cls(cooperation, relay, q, opponent, "challenge", seed, night)
    start = opening(rules, good, mafia, seed, api)
    outcome = continue_game(start, good, mafia, seed, decision_api=api,
                            public_ballots=True, trace=True)
    events = outcome.transcript
    roles = [role.value for role in start.roles]
    prefix = []
    for event in events:
        if event["day"] == 2 and event["event"] == "votes":
            break
        prefix.append(event)
    votes = base.event_payload(events, 2, "votes", {})
    ballots = {p: t for p, t in votes.items() if roles[p] == "civilian"}
    assert all(ballots[r["player"]] == r["target"] for r in api.comparisons)
    doubles = [r for r in api.comparisons if r.get("double")]
    calls = [doubles[0]["calls"][s] for s in sorted(api.pair)] if doubles else []
    decisions = []
    for r in doubles:
        assert calls == [r["calls"][s] for s in sorted(api.pair)]
        decisions.append(dict(player=r["player"], ordinary=r["baseline"], draw=r["draw"],
                              visible=r["visible"]))
    exile = base.event_payload(events, 2, "day_death", {}).get("victim")
    return dict(roles=roles, events=events, comparisons=api.comparisons,
                eligible=[r["player"] for r in doubles], calls=calls, ballots=ballots,
                decisions=decisions, first_votes=list(map(list, votes.items())),
                pk=base.event_payload(events, 2, "pk_votes") is not None,
                exit=exile, exit_role=roles[exile] if exile is not None else "none",
                win=outcome.good_win, prefix=prior.hash_events(prefix), trace=prior.hash_events(events))


def validate_arm(seed, arm):
    if not arm["calls"]:
        assert arm["M0"] == arm["M1"] == arm["M2"]
        return
    calls = arm["calls"]
    assert len(set(calls)) == 2 and None not in calls
    one, two = arm["M1"], arm["M2"]
    votes = dict(one["ballots"])
    for player in one["eligible"]:
        assert votes[player] == calls[base.coin(seed, player)]
    assert [r["player"] for r in two["decisions"]] == two["eligible"]
    assert two["eligible"]
    all_votes = two["first_votes"]
    order = [p for p, _ in all_votes]
    votes = dict(two["ballots"])
    for record in two["decisions"]:
        player, ordinary = record["player"], record["ordinary"]
        index = order.index(player)
        assert record["visible"] == all_votes[:index]
        draw = base.coin(seed, player) if ordinary in calls else None
        assert record["draw"] == draw
        expected = ordinary if draw is None else calls[draw]
        assert votes[player] == expected == all_votes[index][1]
    if one["ballots"] == two["ballots"]:
        assert one["trace"] == two["trace"]


def run_arm(spec, q, seed, night, opponent, details=False):
    old = base.play(spec, q, seed, night, opponent, False)
    if old["eligible"] or details:
        random = base.play(spec, q, seed, night, opponent, True)
        selective = play_selective(spec, q, seed, night, opponent)
    else:
        # There is no first point at which either modified rule can diverge.
        random = selective = old
    arm = base.pack(old, random)
    arm["M2"] = base.pack(old, selective)["M1"]
    if arm["calls"]:
        arm["M2"].update(decisions=selective["decisions"], first_votes=selective["first_votes"])
    validate_arm(seed, arm)
    if details:
        return arm, dict(M0=old, M1=random, M2=selective)
    return arm


def batch(job):
    spec, q, cfg, seeds = job
    rows = []
    for seed in seeds:
        blocks = {night: {op: run_arm(spec, q, seed, night, op) for op in cfg["opponents"]}
                  for night in cfg["night_policies"]}
        rows.append(dict(seed=seed, blocks=blocks))
    return rows


def primary(values, cfg):
    n = len(values)
    gains, losses = values.count(1), values.count(-1)
    discordant = gains + losses
    error = (1 - cfg["confidence"]) / (len(cfg["night_policies"]) * len(cfg["comparators"]))
    share = cfg["conditional_error_share"]
    d = _binomial_bounds(discordant, n, error * (1 - share) / 2)
    p = _binomial_bounds(gains, discordant, error * share / 2) if discordant else (0., 1.)
    corners = [rate * (2 * success - 1) for rate in d for success in p]
    return dict(gains=gains, losses=losses, mean=(gains - losses) / n,
                discordance_ci=list(d), conditional_gain_ci=list(p),
                ci_simultaneous=[min(corners), max(corners)], improved=min(corners) > 0)


def process(arms, cfg):
    active = [a for a in arms if a["calls"]]
    stats = dict(returned=sum(bool(a["pair"]) for a in arms),
                 comparable=sum(bool(a["comparisons"]) for a in arms), double=len(active))
    for key in cfg["rules"]:
        stats[key] = dict(
            wins=sum(a[key]["win"] for a in arms),
            voters=sum(len(a[key]["eligible"]) for a in active),
            outside=sum(dict(a[key]["ballots"])[p] not in a["calls"]
                        for a in active for p in a[key]["eligible"]),
            splits=sum(base.split(a[key], a["calls"]) for a in active),
            pk=sum(a[key]["pk"] for a in active),
            exits=dict(Counter(a[key]["exit_role"] for a in active)),
        )
    choices = Counter()
    for arm in active:
        decisions = arm["M2"]["decisions"]
        draws = sum(r["draw"] is not None for r in decisions)
        choices["randomized"] += draws
        choices["third_person"] += sum(r["draw"] is None and r["ordinary"] is not None
                                       for r in decisions)
        choices["abstained"] += sum(r["ordinary"] is None for r in decisions)
        choices["all_draw"] += draws == len(decisions)
        choices["all_keep"] += draws == 0
        choices["mixed"] += 0 < draws < len(decisions)
    stats["live_choices"] = dict(choices)
    for other in cfg["comparators"]:
        changes = []
        for arm in active:
            actual = dict(arm["M2"]["ballots"])
            changes.append(sum(actual[p] != t for p, t in arm[other]["ballots"]))
        stats["vs_" + other] = dict(
            changed_openings=sum(c > 0 for c in changes), changed_ballots=sum(changes),
            changed_exits=sum(a[other]["exit"] != a["M2"]["exit"] for a in active),
            eligibility_changes=sum(a[other]["eligible"] != a["M2"]["eligible"] for a in active))
    return stats


def gain(arm, other):
    return arm["M2"]["win"] - arm[other]["win"]


def summarize(rows, cfg):
    blocks = {}
    secondary_tail = (1 - cfg["confidence"]) / 48
    for night in cfg["night_policies"]:
        arms = {op: [r["blocks"][night][op] for r in rows] for op in cfg["opponents"]}
        effects = {}
        for other in cfg["comparators"]:
            combined = [gain(a, other) for a in arms[cfg["primary_script"]]]
            ballot = [gain(a, other) for a in arms["ballot"]]
            interaction = [c - b for c, b in zip(combined, ballot, strict=True)]
            effects[other] = dict(combined=primary(combined, cfg),
                                  ballot=_contrast(ballot, 1, secondary_tail),
                                  D=_contrast(interaction, 2, secondary_tail))
        blocks[night] = dict(process={op: process(a, cfg) for op, a in arms.items()}, effects=effects)
    replicated = {other: all(b["effects"][other]["combined"]["improved"] for b in blocks.values())
                  for other in cfg["comparators"]}
    return dict(n=len(rows), logical_outcomes=len(rows) * 12, confidence=cfg["confidence"],
                blocks=blocks, replicated=replicated)


def cases_for(spec, q, rows, cfg):
    cases = {}
    for night in cfg["night_policies"]:
        for label, other, change in (("control", None, 0), ("gain_M0", "M0", 1),
                                     ("loss_M0", "M0", -1), ("gain_M1", "M1", 1),
                                     ("loss_M1", "M1", -1)):
            for row in rows:
                arm = row["blocks"][night]["combined"]
                if (gain(arm, other) != change if other else bool(arm["calls"])):
                    continue
                recovered, games = run_arm(spec, q, row["seed"], night, "combined", details=True)
                assert recovered == arm
                cases[night + "_" + label] = dict(seed=row["seed"], games=games)
                break
    return cases


def freeze(output, cfg, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v60.md", Path(__file__).resolve(),
             ROOT / "tests/test_selective_v60.py", WORKSHOP / "power_v60.py",
             WORKSHOP / "results/power_v60.json", WORKSHOP / "results/v59_votes.json",
             WORKSHOP / "results/v59/manifest.json", ROOT / "mafia_lab/countervote_statistics_v51.py"]
    assets = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    parents = {}
    for name in ("parent_freeze", "study_freeze"):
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
                validate_arm(row["seed"], arm)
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
    output = args.output or (DEFAULT_OUTPUT.with_name("v60_smoke") if args.smoke else DEFAULT_OUTPUT)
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
