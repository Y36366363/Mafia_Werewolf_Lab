"""Post hoc continuation audit of changed ballots under joint pursuit."""

from collections import Counter
from unittest.mock import patch
from scripts import select_v72 as lab

main, run = lab.main, lab.run


def replay(r, st, force=None):
    events = []
    ref = run.sim.ref
    original = ref.continue_game
    method = lab.Select.choose_kill

    def trace(*args, **kwargs):
        game = original(*args, **kwargs, trace=True)
        for e in game.transcript:
            d = e["payload"]
            if e["event"] in ("night_death", "day_death"):
                events.append([e["day"], e["event"], d["victim"]])
            if e["event"] in ("message", "last_words_extension") and d["kind"] in (
                "report",
                "police",
            ):
                events.append(
                    [e["day"], d["context"], d["speaker"], d["target"], d["verdict"]]
                )
        return game

    def fix(self, obs, policy, rng):
        t = method(self, obs, policy, rng)
        if force is not None and obs.day == 1:
            assert force in set(obs.alive) - run.teammates(obs)
            assert not self.chases[-1][3] or force in self.chases[-1][3]
            self.seen[-1]["options"]["joint"] = force
            t = self.chases[-1][2] = self.nights[-1]["target"] = force
        return t

    with (
        patch.object(ref, "continue_game", trace),
        patch.object(lab.Select, "choose_kill", fix),
    ):
        i, x, g = main.play(r["seed"], st, "joint")
    orig = main.branch(r, st)
    assert i == r["info"] and list(map(list, x["day"]["votes"])) == orig["day"]["votes"]
    if force is None:
        assert g == main.path(orig, "joint")
    return dict(win=g["win"], knife=g["hunts"][0][2], events=events)


def audit(rows):
    records = []
    count = Counter()
    with lab.context():
        for r in rows:
            x, y = [main.branch(r, st) for st in ("protect", "select")]
            if x["day"]["votes"] == y["day"]["votes"]:
                continue
            a = replay(r, "protect")
            b = replay(r, "select")
            unchanged = (
                replay(r, "select", a["knife"]) if a["knife"] != b["knife"] else b
            )
            assert a["knife"] == unchanged["knife"]

            def d2(game):
                return next(
                    (t[2] for t in game["events"] if t[:2] == [2, "day_death"]), None
                )

            def role(v):
                return None if v is None else r["info"]["roles"][v]

            count.update(
                changed=1,
                knife_change=int(a["knife"] != b["knife"]),
                direct_flip=int(a["win"] != unchanged["win"]),
                knife_flip=int(b["win"] != unchanged["win"]),
                d2_before_mafia=int(role(d2(a)) == "m"),
                d2_after_mafia=int(role(d2(b)) == "m"),
            )
            records.append(
                dict(
                    seed=r["seed"],
                    roles=r["info"]["roles"],
                    protect=a,
                    select=b,
                    hold_knife=unchanged,
                )
            )
    return dict(counts=dict(count), records=records)


def summary():
    return {s: audit(lab.read(lab.ROOT, s)) for s in ("test", "stress")}


if __name__ == "__main__":
    lab.dump(lab.ROOT / "continuations.json", summary())
