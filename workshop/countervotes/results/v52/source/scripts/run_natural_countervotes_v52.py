"""Measure natural return of both claimants with the frozen Night 2 policy."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import platform
import shutil

import scipy
from scipy.stats import binomtest

from run_continuation_audit_v45 import verify_parent
from run_corroborated_hit_v44 import ROOT, digest, save_gzip, save_json
from run_countervote_components_v51 import OPPONENTS, RECEIVERS, load_study, play
from run_response_cost_v50 import EndOfScreen, StudyAPI
from mafia_lab.countervote_statistics_v51 import summarize_outcomes
from mafia_lab.policies import teammates
from mafia_lab.returning_sources_v47 import ReportTimingAPI, original_pair
from mafia_lab.simulation import continue_game, opening

WORKSHOP = ROOT / "workshop/countervotes"
CONFIG = WORKSHOP / "experiment_v52.json"
PACES = dict(original="original", always="always", protected="protect_lead")


class NaturalStudy(StudyAPI):
    def __init__(self, cooperation, relay, q, pace, screen_only):
        super().__init__(cooperation, relay, q, pace, "neutral", False)
        self.screen_only = screen_only
        self.selection = None

    def choose_kill(self, obs, policy, rng):
        if obs.day != 1:
            return super().choose_kill(obs, policy, rng)

        pair = original_pair(obs)
        # Invoke the inherited choice immediately before v47 would redirect it.
        target = ReportTimingAPI.choose_kill(self, obs, policy, rng)
        allies = teammates(obs)
        claims = {m.speaker for m in obs.messages if m.kind in {"report", "police"}}
        claimants = sorted(claims.intersection(obs.alive).difference(allies))
        self.selection = dict(pair=list(pair), target=target, live_nonteam_claimants=claimants)
        if self.screen_only:
            raise EndOfScreen
        if pair and target not in pair:
            self.pair = pair
            self.night_adjustment = dict(original=target, victim=target)
            source = next((p for p in pair if p in allies), None)
            if source is not None:
                self.prepare_bluff(obs, source, target, rng)
        return target


def natural(spec, q, pace, seed, screen_only=True):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = NaturalStudy(cooperation, relay, q, pace, screen_only)
    initial = opening(rules, good, mafia, seed, api)
    roles = [role.value for role in initial.roles]
    try:
        outcome = continue_game(initial, good, mafia, seed, decision_api=api,
                                public_ballots=True, trace=not screen_only)
    except EndOfScreen:
        outcome = None
    record = api.selection
    if record is not None:
        target = record["target"]
        record["target_role"] = roles[target]
        record["pair_roles"] = [roles[p] for p in record["pair"]]
    if screen_only:
        return record
    return dict(seed=seed, selection=record, win=outcome.good_win, roles=roles,
                events=outcome.transcript, eligible_ballots=len(api.comparisons))


def shared_day_one(row):
    candidates = [row[name]["pair"] if row[name] is not None else [] for name in PACES]
    return candidates[0] if candidates[0] and candidates.count(candidates[0]) == len(PACES) else []


def retained(record):
    return bool(record and record["pair"] and record["target"] not in record["pair"])


def batch(job):
    spec, q, baseline, seeds = job
    flow, groups = [], {}
    for seed in seeds:
        row = dict(seed=seed, **{name: natural(spec, q, pace, seed) for name, pace in PACES.items()})
        flow.append(row)
        pair = shared_day_one(row)
        if not pair:
            continue
        for opponent in OPPONENTS:
            if not retained(row[opponent]):
                continue
            games = {}
            for receiver in RECEIVERS:
                arm = f"{opponent}_{receiver}"
                game = play(spec, q, baseline["arms"][arm], seed, tuple(pair))
                target = row[opponent]["target"]
                assert game["night"] == dict(original=target, victim=target)
                games[arm] = game
            reference = games[f"{opponent}_neutral"]
            assert all(g["prefix"] == reference["prefix"] for g in games.values())
            groups.setdefault(seed, {}).update(games)
    return flow, groups


def proportion(k, n):
    if not n:
        return dict(n=0, count=k, rate=None, ci95=None)
    bounds = binomtest(k, n).proportion_ci()
    return dict(n=n, count=k, rate=k/n, ci95=[bounds.low, bounds.high])


def summarize(flow, groups):
    shared = [row for row in flow if shared_day_one(row)]
    summary = dict(screened=len(flow), shared_day_one=len(shared), opponents={})
    for opponent in OPPONENTS:
        starts = [row[opponent] for row in shared]
        denied = [r for r in starts if not retained(r)]
        survived = len(starts)-len(denied)
        data = [row for row in groups.values() if f"{opponent}_neutral" in row]
        assert len(data) == survived
        opponent_day_one = [row[opponent] for row in flow if row[opponent] and row[opponent]["pair"]]
        # Reuse the same family of interval calculations even if only one opponent returns.
        contrast_data = [{f"{p}_{r}": row[f"{opponent}_{r}"]
                          for p in OPPONENTS for r in RECEIVERS} for row in data]
        outcomes = summarize_outcomes(contrast_data) if data else None
        summary["opponents"][opponent] = dict(
            own_day_one=len(opponent_day_one),
            own_survivors=sum(retained(r) for r in opponent_day_one),
            survival=proportion(survived, len(starts)),
            joint_fraction=proportion(survived, len(flow)),
            killed_source_roles=Counter(r["target_role"] for r in denied),
            live_nonteam_claimant_pool_sizes=Counter(str(len(r["live_nonteam_claimants"])) for r in starts),
            only_pair_claimant_target=sum(r["live_nonteam_claimants"] == [r["target"]]
                                          and r["target"] in r["pair"] for r in starts),
            live_nonteam_claimant_target=sum(r["target"] in r["live_nonteam_claimants"] for r in starts),
            arms={r: dict(wins=sum(row[f"{opponent}_{r}"]["win"] for row in data),
                          eligible_ballots=sum(row[f"{opponent}_{r}"]["counts"].get("eligible", 0) for row in data))
                  for r in RECEIVERS} if data else None,
            paired_effects=outcomes["effects"][opponent] if outcomes else None,
            replacement=outcomes["replacement"][opponent] if outcomes else None,
        )
    common = [row for row in groups.values() if len(row) == 6]
    summary["both_opponents_survival"] = proportion(len(common), len(shared))
    summary["common_outcomes"] = summarize_outcomes(common) if common else None
    return summary


def cases_for(spec, q, baseline, flow):
    first = next((row for row in flow if shared_day_one(row)), None)
    if first is None:
        return {}
    seed, pair = first["seed"], shared_day_one(first)
    cases = {}
    for opponent in OPPONENTS:
        result = natural(spec, q, PACES[opponent], seed, screen_only=False)
        assert result["selection"] == first[opponent]
        assert next(e["payload"]["victim"] for e in result["events"]
                    if e["day"] == 2 and e["event"] == "night_death") == first[opponent]["target"]
        if not retained(first[opponent]):
            assert result["eligible_ballots"] == 0
        protected = play(spec, q, baseline["arms"][f"{opponent}_neutral"], seed, tuple(pair), details=True)
        assert [e for e in result["events"] if e["day"] == 1] == [
            e for e in protected["events"] if e["day"] == 1]
        assert protected["night"]["original"] == first[opponent]["target"]
        cases[opponent] = dict(natural=result, protected=protected)
    return cases


def freeze(output, config, phase):
    paths = [CONFIG, WORKSHOP / "protocol_v52.md", Path(__file__).resolve(),
             ROOT / "tests/test_natural_countervotes_v52.py"]
    assets = {str(path.relative_to(ROOT)): digest(path) for path in paths}
    v51_path = ROOT / config["parent_freeze"]
    v51 = json.loads(v51_path.read_text())
    parents = {config["parent_freeze"]: digest(v51_path)}
    for relative, expected in v51["assets"].items():
        assert digest(v51_path.parent / "source" / relative) == expected
        # v51 documents a post-freeze correction to its read-only verifier.
        if relative != "scripts/verify_countervote_components_v51.py":
            assert digest(ROOT / relative) == expected
    for relative, expected in v51["parents"].items():
        assert digest(ROOT / relative) == expected
        verify_parent(relative, parents)
    data = dict(config=config, phase=phase, assets=assets, parents=parents,
                python=platform.python_version(), scipy=scipy.__version__)
    path = output / "freeze.json"
    if not path.exists():
        for relative in assets:
            copy = output / "source" / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, copy)
        save_json(path, data)
    assert json.loads(path.read_text()) == data
    for relative, expected in assets.items():
        assert digest(output / "source" / relative) == digest(ROOT / relative) == expected


def verify(output):
    manifest = json.loads((output / "manifest.json").read_text())
    frozen = json.loads((output / "freeze.json").read_text())
    freeze(output, frozen["config"], frozen["phase"])
    assert all(digest(output / name) == value for name, value in manifest["files"].items())
    def read(name):
        with gzip.open(output / name, "rt") as handle:
            return json.load(handle)
    flow = read("screen.json.gz")
    groups = read("pairs.json.gz")
    span = frozen["config"][frozen["phase"]]
    assert [row["seed"] for row in flow] == list(range(span["seed_start"], span["seed_start"]+span["n"]))
    expected = {str(row["seed"]): sorted(name for name in OPPONENTS if retained(row[name]))
                for row in flow if shared_day_one(row) and any(retained(row[name]) for name in OPPONENTS)}
    assert {key: sorted({arm.split("_", 1)[0] for arm in row}) for key, row in groups.items()} == expected
    summary = summarize(flow, groups)
    assert summary == json.loads((output / "summary.json").read_text())
    assert manifest["screened"] == len(flow)
    assert manifest["games"] == sum(map(len, groups.values()))
    first = next((row for row in flow if shared_day_one(row)), None)
    for opponent, case in read("cases.json.gz").items():
        assert case["natural"]["seed"] == first["seed"]
        assert case["natural"]["selection"] == first[opponent]
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    phase = "smoke" if args.smoke else "holdout"
    output = args.output or WORKSHOP / "results" / ("v52_smoke" if args.smoke else "v52")
    if args.verify:
        print(json.dumps(verify(output), indent=2))
        return
    if (output / "manifest.json").exists():
        parser.error(f"already completed: {output}")
    output.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG.read_text())
    freeze(output, cfg, phase)
    if args.freeze_only:
        print(f"Frozen {phase} inputs in {output}", flush=True)
        return

    baseline = json.loads((ROOT / cfg["parent_freeze"]).read_text())["config"]
    spec, q = load_study(baseline)
    span = cfg[phase]
    seeds = range(span["seed_start"], span["seed_start"]+span["n"])
    jobs = [(spec, q, baseline, seeds[i:i+64]) for i in range(0, len(seeds), 64)]
    flow, groups = [], {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for screened, surviving in pool.map(batch, jobs):
            flow.extend(screened)
            groups.update(surviving)
            if len(flow) % 1024 == 0:
                print(f"Screened {len(flow)} openings", flush=True)
    summary = summarize(flow, groups)
    cases = cases_for(spec, q, baseline, flow)
    freeze(output, cfg, phase)
    save_gzip(output / "screen.json.gz", flow)
    save_gzip(output / "pairs.json.gz", groups)
    save_gzip(output / "cases.json.gz", cases)
    save_json(output / "summary.json", summary)
    save_json(output / "manifest.json", dict(
        screened=len(flow), games=sum(map(len, groups.values())), case_replays=len(cases)*2,
        files={path.name: digest(path) for path in sorted(output.iterdir()) if path.is_file()}))
    print(json.dumps(verify(output), indent=2), flush=True)


if __name__ == "__main__":
    main()
