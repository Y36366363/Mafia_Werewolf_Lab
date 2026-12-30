"""Bounded online night-two pilot and offline replay of valid proposals."""
import argparse
from dataclasses import asdict
from itertools import combinations
import json
import os
from pathlib import Path
import re

from mafia_lab.coordination_v61 import Decisions, mafia_options
from mafia_lab.engine import Rules, Role, deal
from mafia_lab.policies import GoodPolicy, MafiaPolicy
from mafia_lab.simulation import decision_rng, play
from scripts.run_coordination_v61 import SOURCES, digest

CONFIG = Path("configs/proposals_v62.json")
CFG = json.loads(CONFIG.read_text())
BASE = json.loads(Path(CFG["parent"]).read_text())
FILES = SOURCES + [CONFIG, Path("scripts/run_proposals_v62.py")]


class NightTwo(Decisions):
    def __init__(self, seed, override=None):
        super().__init__("independent", seed)
        self.override = override
        self.view = self.executed = None

    def choose_kill(self, obs, policy, rng):
        target = super().choose_kill(obs, policy, rng)
        if obs.day == 1:
            self.view = obs
            if self.override is not None:
                if self.override not in allowed(obs):
                    raise ValueError("illegal or out-of-pool proposal")
                target = self.override
            self.executed = target
        return target


def allowed(obs):
    return sorted(p for p in obs.alive if p not in {obs.player, *obs.teammates})


def simulate(board, seed, override=None):
    api = NightTwo(seed, override)
    rules = Rules(*map(int, board), **BASE["rules"])
    result = play(rules, GoodPolicy(**BASE["good"]), MafiaPolicy(**BASE["mafia"]),
                  seed, decision_api=api, public_ballots=True)
    # Referee-only outcome labels never enter the request.
    roles = deal(rules, decision_rng(seed, 0, "deal")).roles
    hit = roles[api.executed] == Role.POLICE if api.view else None
    return api.view, dict(target=api.executed, hit=hit, town_win=result.good_win)


def select(board):
    start = CFG["starts"][board]
    for seed in range(start, start + 64):
        view, baseline = simulate(board, seed)
        if (view and set(view.teammates).issubset(view.alive)
                and len(mafia_options(view, night=True)) >= 2):
            return seed, view, baseline
    raise ValueError("no eligible prefix")


def prompt(obs, seat):
    if obs.role != Role.MAFIA or seat not in {obs.player, *obs.teammates} or seat not in obs.alive:
        raise ValueError("living mafia only")
    data = dict(you=seat, mafia=sorted([obs.player, *obs.teammates]),
                initial_counts=[obs.rules.police,obs.rules.mafia,obs.rules.civilians],
                count_order=["police","mafia","civilian"], alive=obs.alive,
                messages=[asdict(m) for m in obs.messages],
                events=[asdict(e) for e in obs.public_events if not e.kind.startswith("live_")],
                options=allowed(obs))
    return CFG["prompt"] + "\n" + json.dumps(data, separators=(",", ":"))


def parse(raw, obs):
    if not isinstance(raw, str) or not re.fullmatch(r"0|[1-9][0-9]?", raw.strip()):
        return None
    seat = int(raw)
    return seat if seat in allowed(obs) else None


def key_for(provider):
    name = provider.upper() + "_API_KEY"
    values = {}
    if Path(".env").exists():
        for line in Path(".env").read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name:
                values[name] = value.strip().strip('"').strip("'")
    key = os.environ.get(name) or values.get(name)
    if not key or key.startswith("your_"):
        raise ValueError("missing provider key")
    return key


def request(provider, message):
    import requests
    model = CFG["providers"][provider]
    key = key_for(provider)
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": key}
        payload = dict(contents=[dict(parts=[dict(text=message)])],
                       generationConfig=dict(temperature=CFG["temperature"],
                                             maxOutputTokens=CFG["max_tokens"]))
    elif provider == "deepseek":
        url = "https://api.deepseek.com/chat/completions"
        headers = {"Authorization": "Bearer " + key}
        payload = dict(model=model, messages=[dict(role="user", content=message)],
                       thinking=dict(type="disabled"), temperature=CFG["temperature"],
                       max_tokens=CFG["max_tokens"])
    else:
        raise ValueError(provider)
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30,
                                 allow_redirects=False)
        if response.status_code != 200:
            return dict(error=f"HTTP {response.status_code}")
        body = response.json()
        if provider == "gemini":
            raw = body["candidates"][0]["content"]["parts"][-1]["text"]
            return dict(raw=raw, model=body.get("modelVersion"), usage=body.get("usageMetadata"))
        return dict(raw=body["choices"][0]["message"]["content"], model=body.get("model"),
                    usage=body.get("usage"))
    except (requests.RequestException, ValueError, IndexError, KeyError, TypeError) as exc:
        return dict(error=type(exc).__name__)


def capture(folder):
    if (CFG["repeats"] != 2 or len(CFG["starts"]) != 2
            or set(CFG["starts"]) != {"224","448"} or CFG["max_tokens"] > 64
            or not set(CFG["providers"]) <= {"gemini","deepseek"}):
        raise ValueError("outside pilot limits")
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"freeze.json").write_text(json.dumps({str(p):digest(p) for p in FILES}, indent=2)+"\n")
    with (folder/"calls.jsonl").open("x") as stream:
        for provider in CFG["providers"]:
            stopped = False
            for board in CFG["starts"]:
                seed, obs, _ = select(board)
                for rep in range(CFG["repeats"]):
                    for seat in sorted([obs.player, *obs.teammates]):
                        if stopped:
                            break
                        message = prompt(obs,seat)
                        result = request(provider, message)
                        row = dict(provider=provider, board=board, seed=seed, seat=seat,
                                   repeat=rep, prompt=message, **result)
                        print(json.dumps(row), file=stream, flush=True)
                        print(provider, board, seat, rep, result.get("error","returned"), flush=True)
                        stopped = "error" in result


def mismatch(pairs):
    valid = [(x,y) for x,y in pairs if x is not None and y is not None]
    return dict(different=sum(x!=y for x,y in valid), pairs=len(valid))


def replay(folder):
    if json.loads((folder/"freeze.json").read_text()) != {str(p):digest(p) for p in FILES}:
        raise ValueError("source drift")
    calls = [json.loads(line) for line in (folder/"calls.jsonl").read_text().splitlines()]
    report = {}
    for board in CFG["starts"]:
        seed, obs, base = select(board)
        team = sorted([obs.player, *obs.teammates])
        report[board] = dict(seed=seed, team=team, script=base, providers={})
        for provider in CFG["providers"]:
            rows = [r for r in calls if r["provider"]==provider and r["board"]==board]
            picks = {}
            for r in rows:
                key = r["repeat"], r["seat"]
                if (key in picks or r["repeat"] not in (0,1) or seed!=r["seed"]
                        or prompt(obs,r["seat"])!=r["prompt"]):
                    raise ValueError("inconsistent call")
                picks[key] = parse(r.get("raw"), obs)
            votes = [[picks.get((i,p)) for p in team] for i in range(2)]
            actions = {}
            for target in sorted({t for t in picks.values() if t is not None}):
                view, outcome = simulate(board,seed,target)
                if view != obs:
                    raise ValueError("prefix changed")
                actions[str(target)] = outcome
            report[board]["providers"][provider] = dict(
                attempted=len(rows), valid=sum(t is not None for t in picks.values()), votes=votes,
                within=mismatch(zip(*votes)),
                between=mismatch(pair for v in votes for pair in combinations(v,2)),
                representative=actions.get(str(votes[0][0])), alternatives=actions)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true", help="contact configured providers, up to 24 requests")
    args = parser.parse_args()
    if args.live:
        capture(args.folder)
    summary = json.dumps(replay(args.folder), indent=2)+"\n"
    if args.live:
        (args.folder/"summary.json").write_text(summary)
    print(summary)
