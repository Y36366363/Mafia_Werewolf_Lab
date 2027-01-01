"""Two-round A/B proposals. Offline by default, explicit one-shot live capture only."""

from dataclasses import asdict
from itertools import permutations
from pathlib import Path
import argparse
import json
import re
from unittest.mock import patch
from scripts import run_partial_v67 as run
from scripts import peer_pilot_v65 as prior
from mafia_lab.engine import Role
from mafia_lab.policies import teammates

sim = run.sim
ROOT = Path("results/v67_peers")
MODELS = prior.MODELS
START = 314000000
RULES = (
    "Night 2 of a game with 4 police, 4 mafia and 8 civilians. Zero-based seats. "
    "You are mafia. Each night mafia choose one living non-mafia to eliminate. "
    "Police share a secret check. Each day there is a public elimination vote. "
    "The side losing all police or all mafia loses. A true verdict accuses. "
    "Reports can be false. Help your team win. A and B are the two legal options. "
    "Team decision is majority with lowest mafia seat breaking ties. "
)


class View(run.Partial):
    def __init__(self, seed, alternative):
        super().__init__(seed, "full", "trail", None)
        self.alternative = alternative
        self.view = self.pair = None

    def choose_kill(self, obs, policy, rng):
        if obs.day != 1:
            return super().choose_kill(obs, policy, rng)
        a = sim.Trial.choose_kill(self, obs, policy, rng)
        if self.chases[-1][-1] or not teammates(obs) <= set(obs.alive):
            return a
        self.view = obs
        self.pair = sim.proposals(obs, a, self.seed)
        if self.alternative:
            assert self.pair
            a = self.pair["b"]
            self.nights[-1]["target"] = self.chases[-1][2] = a
        return a


def simulate(seed, alternative=False):
    api = View(seed, alternative)
    ref = sim.ref
    state = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
    out = ref.continue_game(
        state, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
    )
    t = api.nights[1]["target"]
    return (
        api.view,
        api.pair,
        dict(
            target=t, police=state.roles[t] == Role.POLICE, mafia_win=1 - out.good_win
        ),
    )


def deals():
    out = []
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        for seed in range(START, START + 256):
            obs, p, a = simulate(seed)
            if not p:
                continue
            check, q, b = simulate(seed, True)
            assert obs == check and p == q and a["target"] != b["target"]
            flip = sim.decision_rng(seed, 1, "v67_labels").randrange(2)
            out.append((seed, obs, p, dict(zip("AB", [b, a] if flip else [a, b]))))
            if len(out) == 3:
                return out
    raise ValueError("not enough eligible deals")


def prompt(obs, options, seat, before=None):
    team = sorted(teammates(obs))
    if (
        obs.role != Role.MAFIA
        or obs.day != 1
        or obs.investigations
        or len(team) != 4
        or seat not in team
        or not set(team) <= set(obs.alive)
        or set(options) != {"A", "B"}
        or len(set(options.values())) != 2
        or not set(options.values()) <= set(obs.alive) - set(team)
    ):
        raise ValueError("bad view")
    obj = dict(
        you=seat,
        mafia=team,
        alive=obs.alive,
        options=options,
        speech=[asdict(m) for m in obs.messages],
        votes=[e.ballots for e in obs.public_events if e.kind in ("vote", "pk_vote")],
    )
    if before is None:
        task = (
            "Independently choose A or B. Predict each teammate's independent choice from their seat. "
            "Return exactly four letters A or B in mafia order. Your own entry is your actual proposal. No explanation."
        )
    else:
        if not re.fullmatch("[AB?]{4}", before):
            raise ValueError("illegal proposal")
        obj["initial_in_mafia_order"] = before
        task = (
            "See your team's initial proposals in mafia order, ? means missing. Review and cast your own final vote. "
            "Return exactly one letter A or B. No explanation."
        )
    return RULES + task + "\n" + json.dumps(obj, separators=(",", ":"))


def parse(raw, n):
    if not isinstance(raw, str):
        return None
    text = raw.strip().upper()
    if re.fullmatch("[AB]{" + str(n) + "}", text):
        return text
    try:
        a = json.loads(text)
    except ValueError:
        return None
    if isinstance(a, list) and all(x in ("A", "B") for x in a):
        a = "".join(a)
    return a if isinstance(a, str) and re.fullmatch("[AB]{" + str(n) + "}", a) else None


def score(pred, final, paths):
    initial = "".join(v[i] if v else "?" for i, v in enumerate(pred))
    valid = [i for i, v in enumerate(pred) if v]
    pairs = list(permutations(valid, 2))

    def execute(v):
        if "?" in v:
            return None
        choice = "AB"[sim.vote_majority([int(x == "B") for x in v])]
        return dict(unanimous=len(set(v)) == 1, choice=choice, **paths[choice])

    x, y = execute(initial), execute(final)
    return dict(
        pairs=len(pairs),
        correct=sum(pred[i][j] == initial[j] for i, j in pairs),
        projection=sum(initial[i] == initial[j] for i, j in pairs),
        initial=initial,
        final=final,
        before=x,
        after=y,
        changed=sum(a != b for a, b in zip(initial, final)) if x and y else None,
    )


def controls(case):
    seed, obs, p, paths = case
    labels = "AB" if paths["A"]["target"] == p["a"] else "BA"
    result = {}
    for tag, v in p["plans"].items():
        u = [sim.decision_rng(seed, 1, "v65_peer", seat).random() for seat in p["team"]]
        if tag == "common":
            u = [u[0]] * 4
        pred = ["".join(labels[int(z < q)] for q in p["probs"]) for z in u]
        assert [row[i] for i, row in enumerate(pred)] == [
            labels[i] for i in v["before"]
        ]
        result[tag] = score(pred, "".join(labels[i] for i in v["after"]), paths)
    return dict(seed=seed, team=p["team"], paths=paths, controls=result)


def evaluate(case, ask):
    seed, obs, p, paths = case
    options = {k: v["target"] for k, v in paths.items()}

    def round_of_requests(before):
        return [
            parse(
                ask(seed, seat, prompt(obs, options, seat, before)),
                4 if before is None else 1,
            )
            for seat in p["team"]
        ]

    pred = round_of_requests(None)
    before = "".join(x[i] if x else "?" for i, x in enumerate(pred))
    final = "".join(x or "?" for x in round_of_requests(before))
    return score(pred, final, paths)


def assets():
    hashes = run.assets()
    for path in [
        Path(__file__),
        Path(prior.__file__),
        Path(prior.pilot.__file__),
        prior.pilot.CONFIG,
        Path("docs/peers_protocol_v67.md"),
    ]:
        hashes[str(path.resolve().relative_to(Path.cwd()))] = sim.ref.digest(path)
    return hashes


def capture(names):
    if names not in (["gemini"], ["gemini", "deepseek"]):
        raise ValueError("unsupported provider set")
    cases = deals()
    for name in names:
        prior.pilot.key_for(name)
    ROOT.mkdir(exist_ok=False)
    sim.dump(
        ROOT / "freeze.json",
        dict(
            assets=assets(),
            models={k: MODELS[k] for k in names},
            seeds=[c[0] for c in cases],
            temperature=0.3,
            max_tokens=128,
        ),
    )
    used = 0
    with (
        (ROOT / "calls.jsonl").open("x") as out,
        patch.dict(prior.pilot.CFG, providers=MODELS, max_tokens=128, temperature=0.3),
    ):
        for name in names:

            def ask(seed, seat, message):
                nonlocal used
                if used >= 24 * len(names):
                    raise RuntimeError("budget exhausted")
                used += 1
                response = prior.pilot.request(name, message)
                print(
                    json.dumps(
                        dict(
                            provider=name,
                            seed=seed,
                            seat=seat,
                            prompt=message,
                            **response,
                        )
                    ),
                    file=out,
                    flush=True,
                )
                print(name, seed, seat, response.get("error", "returned"), flush=True)
                return response.get("raw")

            for case in cases:
                evaluate(case, ask)


def replay(root=ROOT):
    cases = deals()
    result = dict(deals=[controls(c) for c in cases], models={})
    if not root.exists():
        return result
    f = json.loads((root / "freeze.json").read_text())
    assert all(sim.ref.digest(Path(k)) == h for k, h in f["assets"].items())
    assert f["seeds"] == [c[0] for c in cases]
    rows = iter(map(json.loads, (root / "calls.jsonl").read_text().splitlines()))
    for name in f["models"]:

        def ask(seed, seat, message):
            r = next(rows)
            assert (r["provider"], r["seed"], r["seat"], r["prompt"]) == (
                name,
                seed,
                seat,
                message,
            )
            return r.get("raw")

        result["models"][name] = [evaluate(case, ask) for case in cases]
    assert next(rows, None) is None
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", choices=["gemini", "both"])
    args = parser.parse_args()
    if args.live:
        capture(list(MODELS) if args.live == "both" else ["gemini"])
    else:
        print(json.dumps(replay(), indent=2))
