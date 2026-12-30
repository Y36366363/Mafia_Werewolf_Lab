"""Post-hoc check of first-day transitions, hidden 448 arm only."""
from collections import Counter
import json
from pathlib import Path

from mafia_lab.coordination_v61 import Decisions
from mafia_lab.policies import GoodPolicy, MafiaPolicy
from mafia_lab.simulation import continue_game, night
from scripts.run_coordination_v61 import CONFIG, digest, openings


def audit():
    root = Path("results/v61")
    cfg = json.loads(CONFIG.read_text())
    for path, value in json.loads((root / "freeze.json").read_text()).items():
        if digest(Path(path)) != value:
            raise ValueError(path)
    good, mafia = GoodPolicy(**cfg["good"]), MafiaPolicy(**cfg["mafia"])
    counts = Counter()
    example = {}
    for line, (seed, state, _) in zip((root/"448.jsonl").read_text().splitlines(),
                                      openings(cfg, "448"), strict=True):
        row = json.loads(line)
        start = night(state, good, mafia, seed, Decisions("independent", seed))
        records = []
        for mode in ("independent", "shared"):
            api = Decisions(mode, seed)
            outcome = continue_game(start, good, mafia, seed, decision_api=api, trace=True,
                                    public_ballots=True)
            arm = row["arms"]["hidden_"+mode]
            if (row["seed"], arm["win"], arm["first"]) != (
                    seed, outcome.good_win, {str(p): t for p, t in api.first.items()}):
                raise ValueError(seed)
            records.append({r["day"]:r["payload"]["victim"] for r in outcome.transcript
                            if r["event"] == "day_death"})
        a, b = records
        counts["games"] += 1
        counts["day1_victim_changed"] += a.get(1) != b.get(1)
        counts["any_day_victim_changed"] += a != b
        if seed == 264000297:
            example = dict(seed=seed, independent=a, shared=b)
    return dict(counts=counts, example=example)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
