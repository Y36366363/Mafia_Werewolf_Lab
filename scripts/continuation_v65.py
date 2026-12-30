"""Fresh paired 448 follow-up isolating a last-words gate."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip, json, sys
from scipy.stats import binomtest

from mafia_lab.disclosure_v65 import Disclosure, cover
from mafia_lab.engine import Message, Role
from mafia_lab.policies import teammates
from scripts.run_disclosure_v65 import ref, freeze, exile
from scripts.analyze_coordination_v63 import effect

BEGIN = 297000000
N = 2048
TIMES = ("legacy", "first", "last", "day2")
HUNTERS = ("chase", "read")
MAIN = (
    ("legacy-stop", "legacy-repeat"),
    ("first-stop", "day2-stop"),
    ("last-stop", "day2-stop"),
    ("last-stop", "first-stop"),
)


class Follow(Disclosure):
    def __init__(self, seed, hunter, timing, stop):
        super().__init__(ref.CFG, seed, timing, hunter)
        self.stop = stop
        self.suppressed = []

    def message(self, obs, policy, rng, context="day", override=None):
        old = self.timing
        if obs.day > 1:
            self.timing = "legacy"
        elif old == "clear_last" and obs.role == Role.POLICE:
            self.timing = "day2" if obs.investigations[0].is_mafia else "last"
        m = super().message(obs, policy, rng, context, override)
        self.timing = old
        if (
            self.stop
            and obs.day >= 2
            and context != "last_words"
            and obs.role == Role.POLICE
            and m.kind in ("police", "report")
            and any(
                a.context == "last_words"
                and a.day == obs.day
                and a.kind == "report"
                and a.speaker in teammates(obs)
                for a in obs.messages
            )
        ):
            self.claims.pop()
            if m.kind == "report":
                assert self.audit_reports.pop() == m
            self.suppressed.append([obs.day, context, obs.player])
            return cover(
                Message(obs.player, "pass", context=context, day=obs.day),
                self.seed,
                self.probability,
            )
        return m


def play(seed, hunter, t, stop):
    api = Follow(seed, hunter, t, stop)
    s = ref.opening(ref.rules("448"), ref.GOOD, ref.MAFIA, seed, api)
    o = ref.continue_game(
        s, ref.GOOD, ref.MAFIA, seed, decision_api=api, public_ballots=True
    )
    roles = "".join(r.value[0] for r in s.roles)
    assert all(roles[p] == "p" for p in api.traces)
    assert all(not u or p in u for d, m, p, u in api.chases)
    for m in api.audit_reports:
        assert roles[m.speaker] == "m" or (
            roles[m.speaker] == "p" and m.verdict == (roles[m.target] == "m")
        )
    return dict(
        win=o.good_win,
        d1=exile(api, 1),
        claims=api.claims,
        hunts=api.chases,
        signals=bool(api.traces),
        roles=roles,
        first=api.first_info,
        stopped=api.suppressed,
    )


def one(seed, full=False):
    data = {}
    for t in TIMES:
        for h in HUNTERS:
            for stop, mode in [(False, "repeat"), (True, "stop")]:
                tag = t + "-" + mode
                base = data.get("chase-" + tag)
                if not full and h == "read" and not base["signals"]:
                    x = base
                elif (
                    not full
                    and stop
                    and not any(
                        c[0] >= 2 and c[1] == "last_words"
                        for c in data[h + "-" + t + "-repeat"]["claims"]
                    )
                ):
                    x = data[h + "-" + t + "-repeat"]
                else:
                    x = play(seed, h, t, stop)
                data[h + "-" + tag] = x
    first = data["chase-first-stop"]["first"]
    roles = data["chase-first-stop"]["roles"]
    assert all(g["first"] == first and g["roles"] == roles for g in data.values())
    return dict(
        seed=seed,
        roles=roles,
        first=first,
        data={
            k: {a: b for a, b in v.items() if a not in ("first", "roles")}
            for k, v in data.items()
        },
    )


def analyze(rows):
    assert [r["seed"] for r in rows] == list(range(BEGIN, BEGIN + N))
    results = {}
    for h in HUNTERS:
        arms = {}
        for t in TIMES:
            for mode in ("repeat", "stop"):
                k = t + "-" + mode
                arms[k] = [r["data"][h + "-" + k] for r in rows]
            for a, b in zip(arms[t + "-repeat"], arms[t + "-stop"]):
                assert a["d1"] == b["d1"] and a["hunts"][:1] == b["hunts"][:1]
                if not b["stopped"]:
                    assert a == b
        arms["clear_last"] = [
            r["data"][h + ("-day2-stop" if r["first"]["hit"] else "-last-stop")]
            for r in rows
        ]
        counts = {
            k: dict(
                wins=sum(g["win"] for g in v),
                changed=sum(bool(g["stopped"]) for g in v),
                public_n3=sum(
                    any(d == 3 and bool(u) for d, m, p, u in g["hunts"]) for g in v
                ),
            )
            for k, v in arms.items()
        }
        comparisons = {}
        for a, b in MAIN + (
            ("clear_last", "last-stop"),
            ("clear_last", "day2-stop"),
            ("last-stop", "legacy-stop"),
        ):
            diff = [x["win"] - y["win"] for x, y in zip(arms[a], arms[b])]
            e = effect(diff)
            if (a, b) in MAIN:
                n = e["gain"] + e["loss"]
                e["adjusted"] = min(1, 8 * binomtest(e["gain"], n).pvalue) if n else 1
            comparisons[a + "_" + b] = e
        results[h] = dict(counts=counts, comparisons=comparisons)
    return results


def assets():
    source = freeze()
    for p in [
        Path("docs/continuation_protocol_v65.md"),
        Path("scripts/run_disclosure_v65.py"),
        Path("scripts/analyze_coordination_v63.py"),
        Path(__file__),
    ]:
        source[str(p.resolve().relative_to(Path.cwd()))] = ref.digest(p)
    return source


def run(root):
    root.mkdir(exist_ok=False)
    source = assets()
    (root / "freeze.json").write_text(
        json.dumps(dict(begin=BEGIN, n=N, assets=source), indent=2) + "\n"
    )
    path = root / "448.jsonl.gz"
    rows = []
    with (
        ProcessPoolExecutor(5) as pool,
        gzip.GzipFile(str(path), "wb", compresslevel=5, mtime=0) as out,
    ):
        for r in pool.map(one, range(BEGIN, BEGIN + N), chunksize=8):
            rows.append(r)
            out.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
            if len(rows) % 256 == 0:
                print(len(rows), flush=True)
    assert source == assets()
    (root / "manifest.json").write_text(
        json.dumps({path.name: ref.digest(path)}, indent=2) + "\n"
    )
    (root / "summary.json").write_text(json.dumps(analyze(rows), indent=2) + "\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
