"""Post-hoc 448 audit of the first differing mafia fallback ballot."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from scripts.run_coordination_v63 import run_game
from scripts.analyze_coordination_v63 import get, read, team_split


def round_outcome(votes):
    counts = Counter(t for t in votes.values() if t is not None)
    return tuple(sorted(t for t, v in counts.items() if v == max(counts.values())))


def audit(job):
    seed, night, reveal, expected = job
    games = []
    for mode in ("I", "S"):
        out, api, state = run_game(
            "448", seed, night, "combined", mafia_draw=mode, reveal=reveal, trace=True
        )
        assert out.good_win == expected[mode]["win"]
        assert [
            [d, k, p, api.ballots[d, k][p]] for d, k, p in api.team_draws
        ] == expected[mode]["team"]
        games.append((out, api, state))
    a, b = games[0][1], games[1][1]
    first = next(k for k in a.ballots if a.ballots[k] != b.ballots[k])
    day, pk = first
    actors = {p for d, k, p in a.team_draws if (d, k) == first}
    x, y = a.ballots[first], b.ballots[first]
    others = {p: t for p, t in x.items() if p not in actors}
    same = others == {p: t for p, t in y.items() if p not in actors}
    assert same and actors == {p for d, k, p in b.team_draws if (d, k) == first}
    top = round_outcome(others)
    roles = games[0][2].roles
    pool = [p for p in x if roles[p].value != "mafia"]
    # PK would require a restricted pool, so explicitly guard this diagnostic.
    assert not pk
    immutable = all(
        round_outcome({**others, **dict.fromkeys(actors, t)}) == top for t in pool
    )
    exiles = [
        [
            (r["day"], r["payload"]["victim"])
            for r in out.transcript
            if r["event"] == "day_death"
        ]
        for out, _, _ in games
    ]
    return dict(
        seed=seed,
        day=day,
        actors=len(actors),
        leaders=top,
        mafia_leader=bool(top) and all(roles[p].value == "mafia" for p in top),
        invariant_to_concentration=immutable,
        changed_leaders=round_outcome(x) != round_outcome(y),
        changed_exiles=exiles[0] != exiles[1],
    )


def main():
    rows = read(Path("results/v63"), "448")
    report = {}
    with ProcessPoolExecutor(6) as workers:
        for night in ("position", "uniform"):
            for reveal in (False, True):
                prefix = night + "_combined_" + ("R" if reveal else "")
                jobs = []
                for row in rows:
                    modes = {tag: get(row, prefix + tag) for tag in ("I", "S")}
                    if team_split(modes["I"]):
                        jobs.append((row["seed"], night, reveal, modes))
                checks = list(workers.map(audit, jobs, chunksize=16))
                report[prefix] = dict(
                    n=len(checks),
                    first_day=Counter(r["day"] for r in checks),
                    **{
                        key: sum(r[key] for r in checks)
                        for key in (
                            "mafia_leader",
                            "invariant_to_concentration",
                            "changed_leaders",
                            "changed_exiles",
                        )
                    },
                    example=checks[0],
                    exceptions=[
                        r for r in checks if not r["invariant_to_concentration"]
                    ],
                )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
