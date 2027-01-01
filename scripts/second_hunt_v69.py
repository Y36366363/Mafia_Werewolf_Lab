"""A public-only counter to relative cover, on independent first-police-death deals."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import gzip, json, sys
from scripts import run_cover_v69 as lab

run = lab.run
ROOT = Path("results/v69_response")
START, N = 332000000, 4096


def recognize(obs, flags):
    team = run.teammates(obs)
    assert obs.role == run.Role.MAFIA and not obs.investigations and obs.day == 1
    votes = next(
        e.ballots for e in obs.public_events if e.day == 1 and e.kind == "vote"
    )
    # The end-of-day record is sorted by seat ID. Restore the public live order.
    votes = sorted(
        votes, key=lambda pair: (pair[0] - obs.deaths[0].player) % obs.rules.n_players
    )
    ev = run.evidence(obs)
    reported = set(ev[0].values())
    if len(reported) != 1:
        return
    pair = run.assess(votes, next(iter(reported)), ev, "crowd")
    if pair and not any(pair[-1]):
        t, a, b = pair[:3]
        if (
            t in team
            and {a, b} <= set(obs.alive) - team
            and 0 < sum(flags.get(b, ())) <= sum(flags.get(a, ()))
        ):
            return b


class Counterplay(lab.Covered):
    def choose_kill(self, obs, policy, rng):
        target = super().choose_kill(obs, policy, rng)
        if obs.day == 1 and not self.chases[-1][3]:
            candidate = recognize(obs, self.traces)
            if candidate is not None:
                self.seen.append(("hunt", target, candidate))
                self.chases[-1][2] = candidate
                self.nights[-1]["target"] = candidate
                return candidate
        return target


def one(seed):
    data = {}
    for st in ("relative", "guard"):
        model = {k: dict(action="joint") for k in lab.MODEL}
        with patch.object(run, "Game", Counterplay):
            i, d, g, seen = run.game(seed, st, "normal", model, watch=True)
        signal = next(
            (x for x in seen if isinstance(x, tuple) and x[0] == "hunt"), None
        )
        joint = g
        if signal and signal[1] != signal[2]:
            j, e, joint, _ = lab.play(seed, st, "joint")
            assert i == j and d == e and joint["hunts"][0][2] == signal[1]
        data[st] = dict(day=d, counter=g, joint=joint, signal=signal)
        if st == "relative" and not d["intervention"]:
            break
    return dict(seed=seed, info=i, data=data)


def task(batch):
    with patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores):
        return [one(s) for s in batch]


def seeds():
    with patch.object(lab.exp, "START", START), patch.object(lab.exp, "N", N):
        return [s for s, r in lab.exp.seeds() if r == "p"]


def execute():
    ROOT.mkdir(exist_ok=False)
    a = lab.assets()
    for p in (Path(__file__), Path("docs/second_hunt_protocol_v69.md")):
        a[str(p.resolve().relative_to(Path.cwd()))] = lab.digest(p)
    run.sim.dump(ROOT / "freeze.json", dict(start=START, n=N, assets=a))
    idx = seeds()
    path = ROOT / "response.jsonl.gz"
    with ProcessPoolExecutor(5) as pool, gzip.GzipFile(str(path), "wb", mtime=0) as fp:
        for batch in pool.map(task, [idx[i : i + 16] for i in range(0, N, 16)]):
            for r in batch:
                fp.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
    run.sim.dump(ROOT / "manifest.json", {path.name: lab.digest(path)})


def analyze():
    f = json.loads((ROOT / "freeze.json").read_text())
    assert f["start"] == START and f["n"] == N
    for k, h in f["assets"].items():
        assert lab.digest(Path(k)) == h
    assert (
        lab.digest(ROOT / "response.jsonl.gz")
        == json.loads((ROOT / "manifest.json").read_text())["response.jsonl.gz"]
    )
    rows = run.read(ROOT, "response")
    assert [r["seed"] for r in rows] == seeds()
    samples = [
        rows[0],
        rows[-1],
        next(r for r in rows if "guard" in r["data"]),
        next(r for r in rows if r["data"]["relative"]["signal"]),
    ]
    assert json.loads(json.dumps(task([r["seed"] for r in samples]))) == samples
    out = {}
    for st in ("relative", "guard"):
        c = Counter()
        for r in rows:
            i = r["info"]
            assert i["hit"] and i["roles"][i["victim"]] == "p"
            d = r["data"].get(st, r["data"]["relative"])
            act = d["day"]["intervention"]
            assert not act or st == "relative"
            c["n"] += 1
            c["acted"] += bool(act)
            a, b = d["counter"], d["joint"]
            c["gain"] += a["win"] > b["win"]
            c["loss"] += a["win"] < b["win"]
            for key, g in (("counter", a), ("joint", b)):
                target = g["hunts"][0][2]
                c[key + "_win"] += g["win"]
                c[key + "_police"] += i["roles"][target] == "p"
                c[key + "_actor"] += bool(act and target == act[0][0])
            if d["signal"]:
                _, old, new = d["signal"]
                assert old == b["hunts"][0][2] and new == a["hunts"][0][2]
                c["detected"] += 1
                c["changed"] += old != new
                c["civil"] += i["roles"][new] == "c"
                c["trigger"] += bool(act and new == act[0][0])
        out[st] = c
    return out


if __name__ == "__main__":
    if "--run" in sys.argv:
        execute()
    else:
        print(json.dumps(analyze(), indent=2))
