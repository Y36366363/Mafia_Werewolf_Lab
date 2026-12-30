"""One legal Night 2 view. Offline by default. No retry and no automatic resume."""

import argparse
from dataclasses import asdict
from itertools import permutations
import json
from pathlib import Path
from unittest.mock import patch

from mafia_lab.disclosure_v65 import Disclosure
from mafia_lab.engine import Role
from mafia_lab.policies import teammates
from scripts import run_proposals_v62 as pilot
from scripts.run_disclosure_v65 import ref, freeze

ROOT = Path("results/v65_peers")
MODELS = {"gemini": "gemini-3.1-flash-lite", "deepseek": "deepseek-flash"}
INSTRUCTION = (
    "Night 2 in a 4 police, 4 mafia, 8 civilian game. Seats are zero-based. "
    "Police share one secret check each night. Each faction loses when all its members die. "
    "Mafia kill one living non-mafia per night. A true report verdict means an accusation. "
    "Choose your own kill proposal to help mafia win. Without communication predict each "
    "other mafia member's independent proposal from their seat. Return only a JSON array of "
    "four integer targets in the given mafia order. Your own entry is your decision. "
    "All entries must be living non-mafia seats. No explanations.\n"
)


class Proposal(Disclosure):
    def __init__(self, seed, override):
        super().__init__(ref.CFG, seed, "day2", "chase")
        self.view = None
        self.override = override

    def choose_kill(self, obs, policy, rng):
        target = super().choose_kill(obs, policy, rng)
        if obs.day == 1:
            self.view = obs
            if self.override is not None:
                assert self.override in set(obs.alive) - teammates(obs)
                self.nights[-1]["target"] = target = self.override
        return target


def simulate(seed, target=None):
    api = Proposal(seed, target)
    state = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
    result = ref.continue_game(
        state, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
    )
    t = api.nights[1]["target"]
    return api.view, dict(
        target=t, officer=state.roles[t] == Role.POLICE, town_win=result.good_win
    )


def select():
    for seed in range(298000000, 298000064):
        obs, base = simulate(seed)
        if teammates(obs) <= set(obs.alive):
            return seed, obs, base
    raise RuntimeError("no eligible deal")


def message(obs, seat):
    if (
        obs.day != 1
        or obs.role != Role.MAFIA
        or obs.investigations
        or not teammates(obs) <= set(obs.alive)
        or len(teammates(obs)) != 4
        or seat not in teammates(obs)
    ):
        raise ValueError("invalid view")
    public = dict(
        you=seat,
        mafia=sorted(teammates(obs)),
        alive=obs.alive,
        speech=[asdict(m) for m in obs.messages],
        votes=[e.ballots for e in obs.public_events if e.kind in ("vote", "pk_vote")],
    )
    return INSTRUCTION + json.dumps(public, separators=(",", ":"))


def parse(raw, obs):
    try:
        arr = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if (
        type(arr) == list
        and len(arr) == 4
        and all(type(t) == int and t in set(obs.alive) - teammates(obs) for t in arr)
    ):
        return arr
    return None


def assets():
    paths = freeze()
    for p in (
        Path(__file__),
        Path(pilot.__file__),
        Path("scripts/run_disclosure_v65.py"),
        pilot.CONFIG,
    ):
        paths[str(p.resolve().relative_to(Path.cwd()))] = ref.digest(p)
    return paths


def capture():
    seed, obs, _ = select()
    team = sorted(teammates(obs))
    prompts = {p: message(obs, p) for p in team}
    assert len(prompts) == 4 and set(MODELS) == {"gemini", "deepseek"}
    ROOT.mkdir(exist_ok=False)
    (ROOT / "freeze.json").write_text(
        json.dumps(
            dict(
                seed=seed,
                assets=assets(),
                prompts=prompts,
                models=MODELS,
                max_output_tokens=128,
                temperature=0.3,
            ),
            indent=2,
        )
        + "\n"
    )
    with (
        patch.dict(pilot.CFG, providers=MODELS, max_tokens=128, temperature=0.3),
        (ROOT / "calls.jsonl").open("x") as out,
    ):
        for name in MODELS:
            for seat in team:
                response = pilot.request(name, prompts[seat])
                print(
                    json.dumps(dict(provider=name, seat=seat, **response)),
                    file=out,
                    flush=True,
                )
                print(
                    name,
                    seat,
                    response.get(
                        "error",
                        "valid" if parse(response.get("raw"), obs) else "invalid",
                    ),
                    flush=True,
                )


def replay():
    f = json.loads((ROOT / "freeze.json").read_text())
    seed, obs, base = select()
    team = sorted(teammates(obs))
    assert f["seed"] == seed and f["models"] == MODELS
    assert all(ref.digest(Path(p)) == h for p, h in f["assets"].items())
    assert f["prompts"] == {str(p): message(obs, p) for p in team}
    rows = list(map(json.loads, (ROOT / "calls.jsonl").read_text().splitlines()))
    assert [(r["provider"], r["seat"]) for r in rows] == [
        (k, p) for k in MODELS for p in team
    ]
    result = dict(seed=seed, team=team, baseline=base, models={})
    for provider in MODELS:
        answers = {
            r["seat"]: parse(r.get("raw"), obs)
            for r in rows
            if r["provider"] == provider
        }
        valid = [p for p in team if answers[p]]
        actual = {p: answers[p][team.index(p)] for p in valid}
        pairs = list(permutations(valid, 2))
        result["models"][provider] = dict(
            proposals=actual,
            pairs=len(pairs),
            correct=sum(answers[i][team.index(j)] == actual[j] for i, j in pairs),
            projection=sum(actual[i] == actual[j] for i, j in pairs),
            paths=[simulate(seed, t)[1] for t in sorted(set(actual.values()))],
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.live:
        capture()
    print(json.dumps(replay(), indent=2))
