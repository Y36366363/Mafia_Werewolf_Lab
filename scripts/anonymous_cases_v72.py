"""Independent sensitive Night 2 cases. Public views rotated before model use."""

from pathlib import Path
from random import Random
from unittest.mock import patch
from scripts import council_v71 as prev
import json

ROOT = Path("results/v72_cases")
START = 351000000
sim = prev.cases.run.sim
digest, dump, load = prev.digest, prev.dump, prev.load


def generate():
    rows = []
    with patch.object(sim.strategies_v16, "seat_scores", sim.seat_scores):
        for s in range(START, START + 12000):
            c = prev.cases.probe(s)
            if c:
                rows.append(c)
                if len(prev.cases.select(rows)) == 16:
                    return json.loads(json.dumps(rows))
    raise ValueError("insufficient cases")


def design():
    rng = Random(72001)
    rot = list(range(16))
    rng.shuffle(rot)
    orders = list(range(8))
    rng.shuffle(orders)
    pairs = list(range(4))
    rng.shuffle(pairs)
    for pair in pairs:
        orders.extend(rng.sample([pair, 7 - pair], 2))
    return list(zip(rot, orders))


def view(c, i):
    offset, code = design()[i]

    def seat(p):
        return (p + offset) % 16 if p is not None else None

    pub = c["public"]
    assert set(pub) == {"mafia", "alive", "speech", "votes"}
    speech = []
    for m in pub["speech"]:
        assert set(m) == {
            "speaker",
            "target",
            "targets",
            "kind",
            "context",
            "day",
            "verdict",
        }
        speech.append(
            dict(
                m,
                speaker=seat(m["speaker"]),
                target=seat(m["target"]),
                targets=list(map(seat, m["targets"])),
            )
        )
    public = dict(
        mafia=list(map(seat, pub["mafia"])),
        alive=list(map(seat, pub["alive"])),
        speech=speech,
        votes=[[[seat(p), seat(t)] for p, t in vote] for vote in pub["votes"]],
    )
    voters = list(map(seat, c["voters"]))
    options = [seat(p["target"]) for p in c["paths"]]
    assert len(set(options)) == 2 and set(options) <= set(public["alive"]) - set(
        public["mafia"]
    )
    assert len(voters) == 3 and set(voters) == set(public["alive"]) & set(
        public["mafia"]
    )
    return dict(
        public=public,
        voters=voters,
        options=options,
        order=[code >> j & 1 for j in range(3)],
    )


def assets():
    a = prev.cases.assets()
    for p in (
        Path(__file__),
        Path(prev.__file__),
        Path("docs/anonymous_protocol_v72.md"),
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def data(n):
    assert n in (12, 16)
    for k, h in load(ROOT / "freeze.json")["assets"].items():
        assert digest(Path(k)) == h
    f = ROOT / "pairs.json"
    assert digest(f) == load(ROOT / "manifest.json")[f.name]
    rows = load(f)
    assert rows == generate()
    return prev.cases.select(rows)[:n]


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=False)
    a = assets()
    dump(ROOT / "freeze.json", dict(start=START, design=design(), assets=a))
    rows = generate()
    f = ROOT / "pairs.json"
    dump(f, rows)
    assert a == assets()
    dump(ROOT / "manifest.json", {f.name: digest(f)})
    print(len(rows), rows[-1]["seed"])
