"""Post-training diagnostics using holdouts only."""

from collections import Counter
from unittest.mock import patch
from scripts import mimic_v71 as exp
from mafia_lab.disclosure_v65 import as_civilian, explain


def audit_civilians(seeds):
    game = exp.Mimic
    run = exp.run
    original = game.vote
    counts = Counter()

    def observe(self, obs, policy, rng, candidates=None):
        chosen = original(self, obs, policy, rng, candidates)
        if obs.role != run.Role.CIVILIAN or obs.day != 1 or candidates is not None:
            return chosen
        p = obs.player
        proposal = explain(as_civilian(obs, p), policy, retain=True)["target"]
        prefix = [
            b for e in obs.public_events if e.kind == "live_vote" for b in e.ballots
        ]
        q = exp.call(prefix, run.evidence(obs), p)
        center = proposal if q is None else q
        draw = run.sim.decision_rng(self.seed, 1, "v66_civil", p)
        error = draw.random() < 0.1
        expected = (
            draw.choice(sorted(set(obs.alive) - {p, center})) if error else center
        )
        counts.update(
            votes=1,
            guard=int(q is not None),
            noisy=int(error),
            mismatch=int(expected != chosen),
        )
        return chosen

    with exp.context(), patch.object(game, "vote", observe):
        for s in seeds:
            exp.main.play(s, "protect", "joint")
    return dict(counts)


def diagnostic(rows):
    main = exp.main
    counts = Counter()
    with exp.context():
        for r in rows:
            mat = main.matrix([r])
            branches = [main.branch(r, st) for st in exp.CFG["pool"]]
            counts.update(
                deals=1,
                same_vote=int(
                    all(
                        x["day"]["votes"] == branches[0]["day"]["votes"]
                        for x in branches
                    )
                ),
                same_knife_each_row=int(
                    all(len(set(x["knives"].values())) == 1 for x in branches)
                ),
                police_can_change_winner=int(any(len(set(c)) > 1 for c in zip(*mat))),
                mafia_can_change_winner=int(any(len(set(row)) > 1 for row in mat)),
                constant=int(len(set(v for row in mat for v in row)) == 1),
            )
    return dict(counts)


def summary():
    result = {}
    for section in ("test", "stress"):
        rows = exp.run.read(exp.ROOT, section)
        counts = diagnostic(rows)
        counts["civilian_replay"] = audit_civilians([r["seed"] for r in rows[:512]])
        result[section] = counts
    return result


if __name__ == "__main__":
    result = summary()
    print(result)
    exp.dump(exp.ROOT / "audit.json", result)
