"""Independent choice and paired private / visible ballot revisions. Offline by default."""

import argparse, json
from pathlib import Path
from unittest.mock import patch
from scripts import diagnostic_v68 as diag
from scripts import peers_v67 as peer

ROOT = Path("results/v68_deliberation")
INPUT = Path("results/v68_diagnostic/selected.json")
MODELS = peer.MODELS
RULES = (
    "Day 1 of a game with 4 police, 4 mafia, 8 civilians. You are a civilian on the police team. "
    "You only know your own role. Seats start at 0. Mafia know each other. Police share a secret check. "
    "A true report verdict is an accusation, not proof. Players can bluff. Public votes are sequential. "
    "The top vote eliminates one player, ties have a runoff. Each night mafia eliminate one non-mafia. "
    "Town wins if all mafia die, loses if all police die. Choose the better of A or B to help town win. "
    "Reply only A or B. "
)


def options(case):
    letter = case["alternative"]
    return {k: case["paths"][int(k == letter)]["target"] for k in "AB"}


def prompt(case, initial=None, visible=False):
    opt = options(case)
    p = case["actor"]
    if len(set(opt.values())) != 2 or not set(opt.values()) <= set(case["alive"]) - {p}:
        raise ValueError("illegal options")
    if any(
        set(m) != {"speaker", "kind", "day", "context", "target", "targets", "verdict"}
        for m in case["speech"]
    ):
        raise ValueError("invalid public message")
    obj = dict(you=p, alive=case["alive"], speech=case["speech"], options=opt)
    if initial is not None:
        if initial not in ("A", "B"):
            raise ValueError("unknown initial answer")
        obj["your_initial"] = initial
        if visible:
            obj["earlier_votes_in_order"] = case["prefix"]
        task = "Reconsider your initial choice using the information below. You may keep or change it."
    else:
        if visible:
            raise ValueError("initial must be independent")
        task = "Choose independently based on the information below."
    return RULES + task + "\n" + json.dumps(obj, separators=(",", ":"))


def order(i):
    return ("private", "visible") if i % 2 == 0 else ("visible", "private")


def evaluate(cases, ask):
    rows = []
    for i, c in enumerate(cases):
        a = peer.parse(ask(i, "initial", prompt(c)), 1)
        picks = {"initial": a}
        if a:
            for mode in order(i):
                picks[mode] = peer.parse(
                    ask(i, mode, prompt(c, a, mode == "visible")), 1
                )
        complete = len(picks) == 3 and all(picks.values())
        detail = {}
        for mode, pick in picks.items():
            if pick:
                alt = pick == c["alternative"]
                path = c["paths"][int(alt)]
                exit_seat = path["exile"]
                detail[mode] = dict(
                    choice=pick,
                    alternative=alt,
                    win=path["win"],
                    mafia_exit=exit_seat is not None and c["roles"][exit_seat] == "m",
                    police_exit=exit_seat is not None and c["roles"][exit_seat] == "p",
                )
        rows.append(
            dict(seed=c["seed"], attack=c["attack"], complete=complete, detail=detail)
        )
    return rows


def summarize(rows):
    valid = [r["detail"] for r in rows if r["complete"]]
    out = dict(complete=len(valid))
    for mode in ("initial", "private", "visible"):
        out[mode] = {
            key: sum(r[mode][key] for r in valid)
            for key in ("alternative", "mafia_exit", "police_exit", "win")
        }
    for mode in ("initial", "private"):
        delta = [r["visible"]["win"] - r[mode]["win"] for r in valid]
        out["visible_vs_" + mode] = dict(
            gain=delta.count(1),
            loss=delta.count(-1),
            switches=sum(r["visible"]["choice"] != r[mode]["choice"] for r in valid),
        )
    return out


def cases():
    manifest = json.loads((INPUT.parent / "manifest.json").read_text())
    assert diag.run.sim.ref.digest(INPUT) == manifest[INPUT.name]
    data = json.loads(INPUT.read_text())
    assert len(data) == 8 and len({x["seed"] for x in data}) == 8
    return data


def assets():
    d = diag.assets()
    for p in (
        INPUT,
        Path(__file__),
        Path(peer.__file__),
        Path(peer.prior.__file__),
        Path(peer.prior.pilot.__file__),
        peer.prior.pilot.CONFIG,
    ):
        d[str(p.resolve().relative_to(Path.cwd()))] = diag.run.sim.ref.digest(p)
    return d


def capture():
    data = cases()
    pilot = peer.prior.pilot
    assert set(MODELS) == {"gemini", "deepseek"}
    for name in MODELS:
        pilot.key_for(name)
    ROOT.mkdir(exist_ok=False)
    diag.run.sim.dump(
        ROOT / "freeze.json",
        dict(assets=assets(), providers=MODELS, temperature=0.3, max_tokens=128),
    )
    total = 0
    with (
        (ROOT / "calls.jsonl").open("x") as f,
        patch.dict(pilot.CFG, providers=MODELS, max_tokens=128, temperature=0.3),
    ):
        for name in MODELS:

            def ask(i, mode, msg):
                nonlocal total
                if total >= 48:
                    raise ValueError("cap")
                total += 1
                result = pilot.request(name, msg)
                print(
                    json.dumps(
                        dict(provider=name, index=i, phase=mode, prompt=msg, **result)
                    ),
                    file=f,
                    flush=True,
                )
                print(name, i, mode, result.get("error", "received"), flush=True)
                return result.get("raw")

            evaluate(data, ask)


def replay():
    data = cases()
    f = json.loads((ROOT / "freeze.json").read_text())
    assert all(diag.run.sim.ref.digest(Path(k)) == v for k, v in f["assets"].items())
    logs = list(map(json.loads, (ROOT / "calls.jsonl").read_text().splitlines()))
    assert len(logs) <= 48
    records = iter(logs)
    result = {}
    for name in MODELS:

        def ask(i, mode, msg):
            x = next(records)
            assert (x["provider"], x["index"], x["phase"], x["prompt"]) == (
                name,
                i,
                mode,
                msg,
            )
            return x.get("raw")

        rows = evaluate(data, ask)
        result[name] = dict(
            rows=rows,
            all=summarize(rows),
            ordinary=summarize(rows[:4]),
            imitated=summarize(rows[4:]),
        )
    assert next(records, None) is None
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true")
    if p.parse_args().live:
        capture()
    else:
        print(json.dumps(replay(), indent=2))
