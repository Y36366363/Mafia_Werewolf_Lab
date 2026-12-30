"""Paired timing experiment. All inputs and imported local sources pinned before play."""

import argparse
import gzip
import json
import platform
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from mafia_lab.disclosure_v65 import Disclosure
from mafia_lab.simulation import decision_rng
from scripts.run_mechanisms_v64 import exile
from scripts import run_coordination_v63 as ref

CONFIG = Path("configs/disclosure_v65.json")
CFG = json.loads(CONFIG.read_text())


def play(board, seed, timing, hunter, mask="none", imitation=1, trace=False):
    api = Disclosure(ref.CFG, seed, timing, hunter, mask, imitation)
    state = ref.opening(ref.rules(board), ref.GOOD, ref.MAFIA, seed, api)
    result = ref.continue_game(
        state,
        ref.GOOD,
        ref.MAFIA,
        seed,
        decision_api=api,
        public_ballots=True,
        trace=trace,
    )
    roles = "".join(r.value[0] for r in state.roles)
    for m in api.audit_reports:
        assert roles[m.speaker] != "c"
        if roles[m.speaker] == "p":
            assert m.verdict == (roles[m.target] == "m")
    assert api.first_info
    assert all(roles[p] == "p" for p in api.traces), (
        board,
        seed,
        timing,
        hunter,
        mask,
        api.traces,
        roles,
    )
    for day, method, victim, known in api.chases:
        assert roles[victim] != "m" and (not known or victim in known)
        assert not known or method == "public"
    if trace:
        return result, api, state
    return dict(
        win=result.good_win,
        roles=roles,
        first=api.first_info,
        claims=api.claims,
        nights=[x["target"] for x in api.nights],
        hunts=api.chases,
        signals=api.traces,
        edits=api.cover_edits,
        opportunities=len(api.responses),
        exits=[exile(api, d) for d in range(1, result.nights + 1)],
        ballots=[list(api.ballots.get((d, False), {}).items()) for d in (1, 2)],
        compare=len(api.comparisons),
    )


def one(board, seed, full=False):
    data, alias = {}, {}

    def arm(key, timing, hunter, mask="none", imitation=1, same=None):
        if same and not full:
            alias[key] = alias.get(same, same)
            return data[alias[key]]
        data[key] = play(board, seed, timing, hunter, mask, imitation)
        return data[key]

    arm("position", "legacy", "position")
    for t in CFG["policies"]:
        k = "chase-" + t
        g = arm(k, t, "chase")
        arm("read-" + t, t, "read", same=None if g["signals"] else k)
    for t in CFG["mask_policies"]:
        for mask in CFG["masks"]:
            k = "chase-" + t + "-" + mask
            g = arm(k, t, "chase", mask)
            arm(
                "read-" + t + "-" + mask,
                t,
                "read",
                mask,
                same=None if g["signals"] else k,
            )
    for t in CFG["sweep"]:
        k = "chase-" + t
        arm(
            "natural-" + t,
            t,
            "chase",
            imitation=0,
            same=None if data[k]["opportunities"] else k,
        )
    roles = data["position"]["roles"]
    first = data["position"]["first"]
    for g in data.values():
        assert g.pop("roles") == roles and g.pop("first") == first
        assert g["nights"][0] == data["position"]["nights"][0]
    return dict(
        seed=seed,
        roles=roles,
        first=first,
        data=data,
        alias=alias,
        mix=decision_rng(seed, 1, "v65_release", first["leader"]).random(),
        imitation=decision_rng(seed, 1, "v65_imitate").random(),
    )


def freeze():
    assets = ref.freeze()
    for p in [
        CONFIG,
        Path(ref.__file__),
        Path(__file__),
        Path("scripts/run_mechanisms_v64.py"),
        Path("configs/mechanisms_v64.json"),
        Path("docs/disclosure_protocol_v65.md"),
    ]:
        assets[str(p.resolve().relative_to(Path.cwd()))] = ref.digest(p)
    return assets


def batch(args):
    b, start = args
    return [one(b, i) for i in range(start, start + 8)]


def run(root, jobs):
    root.mkdir(exist_ok=False, parents=True)
    assets = freeze()
    (root / "freeze.json").write_text(
        json.dumps(
            dict(python=platform.python_version(), assets=assets, config=CFG), indent=2
        )
        + "\n"
    )
    manifest = {}
    with ProcessPoolExecutor(jobs) as pool:
        for board, (begin, n) in CFG["boards"].items():
            path = root / (board + ".jsonl.gz")
            assert n % 8 == 0
            tasks = [(board, begin + i) for i in range(0, n, 8)]
            with gzip.GzipFile(str(path), "wb", compresslevel=5, mtime=0) as stream:
                for i, rows in enumerate(pool.map(batch, tasks)):
                    for row in rows:
                        stream.write(
                            (json.dumps(row, separators=(",", ":")) + "\n").encode()
                        )
                    if (i + 1) % 16 == 0:
                        print(board, (i + 1) * 8, flush=True)
            manifest[path.name] = ref.digest(path)
    assert freeze() == assets
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=6)
    args = p.parse_args()
    run(args.output, args.jobs)
