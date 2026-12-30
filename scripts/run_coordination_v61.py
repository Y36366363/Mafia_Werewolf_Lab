"""Run with python3 -m scripts.run_coordination_v61 from the repository root."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import combinations, product
import json
from math import sqrt
from pathlib import Path
import statistics

from mafia_lab.coordination_v61 import Decisions
from mafia_lab.engine import Role, Rules, deal, from_roles, resolve_night
from mafia_lab.policies import GoodPolicy, MafiaPolicy
from mafia_lab.simulation import continue_game, decision_rng, night
from mafia_lab.statistics import paired_summary
from mafia_lab.tiny import run_tiny_benchmark

CONFIG = Path("configs/coordination_v61.json")
SOURCES = [CONFIG, Path("scripts/run_coordination_v61.py")] + [
    Path("mafia_lab") / (m + ".py") for m in
    ("__init__", "engine", "policies", "simulation", "statistics", "tiny", "coordination_v61")]


def deals(rules):
    seats = range(rules.n_players)
    for police in combinations(seats, rules.police):
        for mafia in combinations([s for s in seats if s not in police], rules.mafia):
            yield from_roles([Role.POLICE if s in police else Role.MAFIA if s in mafia
                              else Role.CIVILIAN for s in seats], rules)


def openings(cfg, board):
    spec = cfg["boards"][board]
    rules = Rules(*map(int, board), **cfg["rules"])
    start = spec["start"]
    if spec["design"] == "sample":
        for seed in range(start, start + spec["n"]):
            yield seed, deal(rules, decision_rng(seed, 0, "deal")), None
    else:
        seed = start
        for state in deals(rules):
            actions = [None]
            if spec["design"] == "enumerate_deals_and_first_night":
                actions = product((p for p in state.alive if state.roles[p] != Role.MAFIA),
                                  (p for p in state.alive if state.roles[p] != Role.POLICE))
            for action in actions:
                yield seed, state, action
                seed += 1
        if seed != start + spec["n"]:
            raise ValueError("enumeration does not match configuration")


def run_pair(args):
    cfg, (seed, state, action) = args
    good = GoodPolicy(**cfg["good"])
    mafia = MafiaPolicy(**cfg["mafia"])
    start = (resolve_night(state, *action) if action else
             night(state, good, mafia, seed, Decisions("independent", seed)))
    arms = {}
    for reveal, mode in product(cfg["reveal"], cfg["modes"]):
        api = Decisions(mode, seed)
        out = continue_game(start, good, mafia, seed, decision_api=api,
                            public_ballots=cfg["public_ballots"], reveal_roles=reveal)
        arms[("open_" if reveal else "hidden_") + mode] = dict(
            win=out.good_win, nights=out.nights, first=api.first,
            night2=api.probe, civilian_day2=api.day2_civilian)
    return dict(seed=seed, roles="".join(r.value[0] for r in state.roles),
                kill=start.deaths[0].player, check=start.investigations[0].target, arms=arms)


def disagreement(votes):
    pairs = list(combinations(votes, 2))
    return sum(x != y for x, y in pairs) / len(pairs)


def summarize(rows, sampled):
    groups = {key: [r["arms"][key] for r in rows] for key in rows[0]["arms"]}
    wins = {key: [a["win"] for a in arm] for key, arm in groups.items()}
    summary = {}
    for key, arm in groups.items():
        first = [a["first"] for a in arm if len(a["first"]) >= 2]
        probes = [a["night2"] for a in arm if a["night2"]]
        eligible = [p for p in probes if len(p["members"]) >= 2 and len(p["options"]) >= 2]
        summary[key] = dict(wins=sum(wins[key]), day1_multi=len(first),
                            day1_split=sum(len(set(b.values())) > 1 for b in first),
                            day2_civilian=sum(a["civilian_day2"] for a in arm),
                            night2_reached=len(probes), night2_eligible=len(eligible),
                            night2_pair_disagreement={
                                mode: statistics.mean(disagreement(p[mode]) for p in eligible)
                                if eligible else None for mode in ("independent", "anchor", "ego")
                            }, night2_independent_expectation=statistics.mean(
                                1 - 1 / len(p["options"]) for p in eligible) if eligible else None)
    pairs = [(f"{v}_independent", f"{v}_shared") for v in ("hidden", "open")]
    pairs += [(f"hidden_{m}", f"open_{m}") for m in ("independent", "shared")]
    contrasts = {}
    for a, b in pairs:
        result = paired_summary(wins[a], wins[b])
        contrasts[b + "_minus_" + a] = {k: result[k] for k in
            ("delta", "improved", "worsened", "unchanged")}
        if sampled:
            contrasts[b + "_minus_" + a]["ci95_normal"] = result["ci95_normal"]
    diff = [o_s - o_i - h_s + h_i for o_s, o_i, h_s, h_i in zip(
        wins["open_shared"], wins["open_independent"], wins["hidden_shared"],
        wins["hidden_independent"])]
    d = statistics.mean(diff)
    interaction = {"delta": d}
    if sampled:
        half = 1.95996398454 * statistics.stdev(diff) / sqrt(len(rows))
        interaction["ci95_normal"] = [d - half, d + half]
    return dict(n=len(rows), arms=summary, paired=contrasts, interaction=interaction)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(output, jobs):
    cfg = json.loads(CONFIG.read_text())
    output.mkdir(parents=True, exist_ok=False)
    sources = {str(p): digest(p) for p in SOURCES}
    (output / "freeze.json").write_text(json.dumps(sources, indent=2) + "\n")
    tiny = run_tiny_benchmark(output / "tiny.json")
    if tiny["value_exact"] != "8/27" or tiny["certificate"]["restricted_gap_exact"] != "0":
        raise AssertionError("tiny benchmark drift")
    report = {}
    with ProcessPoolExecutor(jobs) as pool:
        for board, spec in cfg["boards"].items():
            rows = list(pool.map(run_pair, ((cfg, x) for x in openings(cfg, board)), chunksize=12))
            path = output / (board + ".jsonl")
            with path.open("w") as stream:
                for row in rows:
                    stream.write(json.dumps(row, separators=(",", ":")) + "\n")
            report[board] = summarize(rows, spec["design"] == "sample")
            report[board]["raw_sha256"] = digest(path)
            print(board, len(rows), "openings", flush=True)
    if sources != {str(p): digest(p) for p in SOURCES}:
        raise RuntimeError("source changed during evaluation")
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    run(args.output, args.jobs)
