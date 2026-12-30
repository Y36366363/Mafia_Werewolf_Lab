"""Complete the interrupted Gemini pilot within the original 24-attempt limit."""
import argparse
import json
from pathlib import Path

from scripts import run_proposals_v62 as pilot
from scripts.gemini_followup_v62 import MODEL, ORIGINAL, SOURCE, replay

PRIOR = Path("results/v62_gemini")
ROOT = Path("results/v62_completed")
FILES = [SOURCE, Path("scripts/complete_gemini_v62.py"), ORIGINAL, PRIOR/"calls.jsonl"]


def capture():
    replay(PRIOR)
    prior = [json.loads(line) for line in (PRIOR/"calls.jsonl").read_text().splitlines()]
    if len(prior)!=8 or prior[-1].get("error")!="ProxyError" or len(ORIGINAL.read_text().splitlines())!=13:
        raise ValueError("unexpected existing budget use")
    ROOT.mkdir(exist_ok=False)
    (ROOT/"freeze.json").write_bytes((PRIOR/"freeze.json").read_bytes())
    (ROOT/"completion.json").write_text(json.dumps({str(p):pilot.digest(p) for p in FILES},indent=2)+"\n")
    pilot.CFG["providers"]["gemini"] = MODEL
    with (ROOT/"calls.jsonl").open("x") as out:
        # Merge the seven valid results, retaining failures in the original files.
        for row in prior[:-1]:
            print(json.dumps(row),file=out)
        for board, rep, seat in (("448",1,12), ("224",0,4), ("224",0,6)):
            seed, obs, _ = pilot.select(board)
            message = pilot.prompt(obs,seat)
            result = pilot.request("gemini",message)
            print(json.dumps(dict(provider="gemini",board=board,seed=seed,seat=seat,repeat=rep,
                                  prompt=message,**result)),file=out,flush=True)
            if "error" in result:
                break


def completed():
    if json.loads((ROOT/"completion.json").read_text())!={str(p):pilot.digest(p) for p in FILES}:
        raise ValueError("completion drift")
    if (ROOT/"calls.jsonl").read_text().splitlines()[:7] != (PRIOR/"calls.jsonl").read_text().splitlines()[:7]:
        raise ValueError("invalid merge")
    return {b:r["providers"]["gemini"] for b,r in pilot.replay(ROOT).items()}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    args = parser.parse_args()
    if args.live:
        capture()
    summary = json.dumps(completed(),indent=2)+"\n"
    if args.live:
        (ROOT/"summary.json").write_text(summary)
    print(summary)
