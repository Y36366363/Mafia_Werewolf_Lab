"""Post-hoc check of which source the unique matched countervote favors."""

from collections import Counter
import json
from pathlib import Path

from scripts.analyze_coordination_v63 import get, read
from scripts.run_coordination_v63 import CFG, run_game


def audit(board, rows, night):
    prefix = night + "_combined_"
    groups = {}
    for row in rows:
        m, n = (get(row, prefix + name) for name in ("M0", "N"))
        if not m["single"]:
            continue
        out, api, state = run_game(
            board, row["seed"], night, "combined", "M0", trace=True
        )
        assert out.good_win == m["win"]
        assert list(map(list, api.ballots[2, False].items())) == m["ballots"][1]
        assert n["exiles"][0] == m["exiles"][0]
        sources = {r["supported"] for r in api.comparisons}
        assert len(sources) == 1 and None not in sources
        source = sources.pop()
        challengers = {
            p
            for r in api.comparisons
            for votes in r["bundled_challenges"].values()
            for p in votes
        }
        assert len(challengers) == 1
        key = "exiled" if challengers.pop() == m["exiles"][0] else "not_exiled"
        c = groups.setdefault(key, Counter())
        c["n"] += 1
        c["supported_police"] += state.roles[source].value == "police"
        c["different_ballots"] += m["ballots"][1] != n["ballots"][1]
        c["gain"] += m["win"] > n["win"]
        c["loss"] += m["win"] < n["win"]
    return groups


if __name__ == "__main__":
    results = {}
    for board in CFG["boards"]:
        rows = read(Path("results/v63"), board)
        for night in CFG["night"]:
            results[board + "_" + night] = audit(board, rows, night)
    print(json.dumps(results, indent=2))
