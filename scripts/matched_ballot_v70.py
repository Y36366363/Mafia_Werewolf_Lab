"""Single controlled deviation, measuring whether the partner's identity matters."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from unittest.mock import patch
import gzip, json, sys
from scripts import late_ally_v70 as late

main, run = late.main, late.run
ROOT = Path("results/v70_matched")
START, N = 343000000, 1536
HUNTERS = ("joint", "watch", "recipient")
ARMS = ("keep", "ally", "outside")


def winner(prefix, suffix, vote, alive, team):
    tally = Counter(t for _, t in prefix if t is not None)
    tally[vote] += 1
    leader = tally.most_common(1)[0][0]
    if leader not in team and all(
        tally[q] + len(suffix) - int(q in suffix) < tally[leader]
        for q in alive
        if q != leader
    ):
        return leader


class Single(late.Late):
    def __init__(self, *args, arm, **kw):
        super().__init__(*args, **kw)
        self.arm70 = arm
        self.used = False

    def vote(self, obs, policy, rng, candidates=None):
        n, m = len(self.hidden_votes), len(self.interventions)
        old = late.lab.Covered.vote(self, obs, policy, rng, candidates)
        if self.used or n == len(self.hidden_votes) or m != len(self.interventions):
            return old
        if not any(c.target == old and c.is_mafia for c in obs.investigations):
            return old
        prefix = [
            b for e in obs.public_events if e.kind == "live_vote" for b in e.ballots
        ]
        targets = set(self.ev[0].values())
        if len(targets) != 1:
            return old
        pair = run.assess(prefix, next(iter(targets)), self.ev, "guard")
        if not pair or pair[0] != old:
            return old
        team = run.teammates(obs)
        suffix = run.speech_order(obs)[len(prefix) + 1 :]
        lead = winner(prefix, suffix, old, obs.alive, team)
        if lead is None:
            return old
        pool = {
            p
            for p in obs.alive
            if p not in (obs.player, old)
            and winner(prefix, suffix, p, obs.alive, team) == lead
        }
        if not pool & team or not pool - team:
            return old
        self.used = True
        options = dict(keep=old)
        for name, choices in [("ally", pool & team), ("outside", pool - team)]:
            options[name] = run.sim.decision_rng(
                self.seed, 1, "matched_" + name, obs.player
            ).choice(sorted(choices))
        self.seen.append(
            dict(
                kind="candidate",
                actor=obs.player,
                leader=lead,
                k=len(prefix),
                options=options,
            )
        )
        v = options[self.arm70]
        self.ballots[1, False][obs.player] = v
        return v


def task(idx):
    rows = []
    with (
        late.context(),
        patch.object(run.sim.strategies_v16, "seat_scores", run.sim.seat_scores),
    ):
        for s in idx:
            data = {}
            for arm in ARMS:
                with patch.object(main, "Ally", partial(Single, arm=arm)):
                    i, x, g = main.play(s, "protect", "joint")
                    if not x["keys"]:
                        assert arm == "keep"
                        break
                    paths = {x["knives"]["joint"]: g}
                    for h in HUNTERS:
                        t = x["knives"][h]
                        if t not in paths:
                            j, y, path = main.play(s, "protect", h)
                            assert j == i and x == y
                            paths[t] = path
                    data[arm] = dict(**x, paths=paths)
            rows.append(dict(seed=s, info=i, data=data))
    return rows


def seeds():
    with patch.object(late.lab.exp, "START", START), patch.object(late.lab.exp, "N", N):
        return [s for s, r in late.lab.exp.seeds() if r == "p"]


def execute():
    ROOT.mkdir(exist_ok=False)
    a = late.assets()
    for p in (Path(__file__), Path("docs/matched_ballot_protocol_v70.md")):
        a[str(p.resolve().relative_to(Path.cwd()))] = main.digest(p)
    run.sim.dump(ROOT / "freeze.json", dict(start=START, n=N, assets=a))
    idx = seeds()
    path = ROOT / "paired.jsonl.gz"
    with ProcessPoolExecutor(4) as pool, gzip.GzipFile(str(path), "wb", mtime=0) as fp:
        for batch in pool.map(task, [idx[k : k + 8] for k in range(0, N, 8)]):
            for r in batch:
                fp.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
    run.sim.dump(ROOT / "manifest.json", {path.name: main.digest(path)})


def analyze():
    f = json.loads((ROOT / "freeze.json").read_text())
    assert f["n"] == N and f["start"] == START
    for p, h in f["assets"].items():
        assert main.digest(Path(p)) == h
    assert (
        main.digest(ROOT / "paired.jsonl.gz")
        == json.loads((ROOT / "manifest.json").read_text())["paired.jsonl.gz"]
    )
    rows = run.read(ROOT, "paired")
    assert [r["seed"] for r in rows] == seeds()
    active = [r for r in rows if r["data"]]
    check = [rows[0], active[0], active[-1], rows[-1]]
    assert json.loads(json.dumps(task([r["seed"] for r in check]))) == check
    out = {a: {h: Counter() for h in HUNTERS} for a in ARMS}
    roles = Counter()
    for r in active:
        ref = r["data"]["keep"]
        (a,) = ref["keys"]
        k = a["k"]
        seats = r["info"]["roles"]
        assert (
            seats[a["actor"]] == seats[a["options"]["ally"]] == "p"
            and seats[a["options"]["outside"]] != "p"
        )
        roles[seats[a["options"]["outside"]]] += 1
        for arm, x in r["data"].items():
            assert x["keys"] == [a] and x["day"]["exile"] == a["leader"]
            assert x["day"]["votes"][:k] == ref["day"]["votes"][:k]
            assert x["day"]["votes"][k] == [a["actor"], a["options"][arm]]
            for h, c in out[arm].items():
                t = x["knives"][h]
                c["police"] += seats[t] == "p"
                c["actor"] += t == a["actor"]
                c["ally"] += t == a["options"]["ally"]
                win = main.path(x, h)["win"]
                c["wins"] += win
                c["gain"] += win > main.path(ref, h)["win"]
                c["loss"] += win < main.path(ref, h)["win"]
    return dict(n=len(rows), active=len(active), outsiders=roles, results=out)


if __name__ == "__main__":
    if "--run" in sys.argv:
        execute()
    else:
        print(json.dumps(analyze(), indent=2))
