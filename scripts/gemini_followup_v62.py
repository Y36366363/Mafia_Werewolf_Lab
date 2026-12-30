"""Separate Gemini model after the first endpoint failed. No retries or pooling."""
import argparse
import json
from pathlib import Path

from scripts import run_proposals_v62 as pilot

SOURCE = Path("scripts/gemini_followup_v62.py")
ORIGINAL = Path("results/v62/calls.jsonl")
MODEL = "gemini-3.1-flash-lite"


def capture(folder):
    previous = [json.loads(r) for r in ORIGINAL.read_text().splitlines()]
    if len(previous) != 13 or previous[0].get("error") != "HTTP 404":
        raise ValueError("unexpected first batch")
    folder.mkdir(parents=True,exist_ok=False)
    freeze = {str(p):pilot.digest(p) for p in pilot.FILES}
    (folder/"freeze.json").write_text(json.dumps(freeze,indent=2)+"\n")
    protocol = dict(model=MODEL, source=pilot.digest(SOURCE), parent=pilot.digest(ORIGINAL),
                    cap=24-len(previous), order=["448","224"])
    (folder/"followup.json").write_text(json.dumps(protocol,indent=2)+"\n")
    count = 0
    with (folder/"calls.jsonl").open("x") as stream:
        for board in protocol["order"]:
            seed, obs, _ = pilot.select(board)
            for i in range(2):
                for seat in sorted([obs.player,*obs.teammates]):
                    if count >= protocol["cap"]:
                        return
                    message = pilot.prompt(obs,seat)
                    count += 1
                    result = pilot.request("gemini",message)
                    row = dict(provider="gemini",board=board,seed=seed,repeat=i,seat=seat,
                               prompt=message,**result)
                    print(json.dumps(row),file=stream,flush=True)
                    print(count,board,result.get("error","returned"),flush=True)
                    if "error" in result:
                        return


def replay(folder):
    protocol = json.loads((folder/"followup.json").read_text())
    if (protocol["source"] != pilot.digest(SOURCE) or protocol["parent"] != pilot.digest(ORIGINAL)
            or protocol["model"] != MODEL):
        raise ValueError("follow-up drift")
    data = pilot.replay(folder)
    return {b:r["providers"]["gemini"] for b,r in data.items()}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    args = parser.parse_args()
    root = Path("results/v62_gemini")
    if args.live:
        pilot.CFG["providers"]["gemini"] = MODEL
        capture(root)
    summary = json.dumps(replay(root),indent=2)+"\n"
    if args.live:
        (root/"summary.json").write_text(summary)
    print(summary)
