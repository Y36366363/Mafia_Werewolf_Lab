"""Offline controls with evidence ablation and the v71 two learned checkpoints."""

from pathlib import Path
from unittest.mock import patch
from random import Random
import json, gzip
from scripts import local_council_v71 as old, anonymous_v72 as live
from scripts import analyze_anonymous_v72 as stats

ROOT = Path("results/v72_local")
REASONS = [
    "prioritize voting evidence when identifying possible police",
    "prioritize speech evidence when identifying possible police",
]


def prompt(v, p, mode, swap, packet, peers):
    d = v["public"]

    def seat(x):
        return str(x + 1) if x is not None else "none"

    text = (
        "Night 2. You are mafia "
        + seat(p)
        + ". Mafia: "
        + ", ".join(map(seat, d["mafia"]))
        + ". Alive: "
        + ", ".join(map(seat, d["alive"]))
        + ". Find police to help mafia win. "
    )
    if mode != "without_vote":
        text += (
            "Public votes: "
            + ", ".join(seat(a) + " for " + seat(t) for a, t in d["votes"][0])
            + ". "
        )
    if mode in live.MODES:
        text += (
            "You chose " + seat(packet[p]["choice"]) + ". " + packet[p]["reason"] + ". "
        )
        if mode not in ("solo", "repeat"):
            for j, q in enumerate(peers):
                text += "Anonymous note: "
                if mode in ("votes", "both"):
                    text += "choose " + seat(packet[q]["choice"]) + ". "
                if mode in ("both", "why"):
                    text += packet[q]["reason"] + ". "
                if mode == "text":
                    text += live.neutral(j, 7) + " "
    opts = v["options"][:: 1 - 2 * swap]
    if mode != "without_speech":
        for t in opts:
            speech = ", ".join(
                m["kind"] + (" " + seat(m["target"]) if m["target"] is not None else "")
                for m in d["speech"]
                if m["speaker"] == t and m["context"] == "day"
            )
            text += seat(t) + " said: " + speech + ". "
    text += "Eliminate " + " or ".join(map(seat, opts)) + "? My choice is MASKTOKEN."
    return text, list(map(seat, v["options"]))


def experiment(cases, score):
    rows = []
    for i, c in enumerate(cases):
        v = live.cases.view(c, i)
        ps = v["voters"]
        rng = Random(72100 + i)
        peers = {p: rng.sample([q for q in ps if q != p], 2) for p in ps}
        packet = {}
        result = dict(packet=packet)
        raw = {}
        for mode in ("propose", "without_vote", "without_speech", *live.MODES):
            jobs = [(p, b) for p in ps for b in (0, 1)]
            values = score([prompt(v, p, mode, b, packet, peers[p]) for p, b in jobs])
            raw[mode] = values
            if mode == "without_speech":
                for j, p in enumerate(ps):
                    out = []
                    for k in (2 * j, 2 * j + 1):
                        a, b = raw["propose"][k]
                        index = int(b > a)

                        def margin(key):
                            x, y = raw[key][k]
                            return (x - y) * (1 - 2 * index)

                        reason = int(margin("without_vote") > margin("without_speech"))
                        out.append(
                            dict(choice=v["options"][index], reason=REASONS[reason])
                        )
                    result.setdefault("propose", {})[p] = out
                    packet[p] = out[v["order"][j]]
            if mode in live.MODES:
                result[mode] = {
                    p: [v["options"][int(b > a)] for a, b in values[j * 2 : j * 2 + 2]]
                    for j, p in enumerate(ps)
                }
        rows.append(dict(raw=raw, record=result))
    return rows


def assets():
    a = live.assets()
    for f in (
        Path(old.__file__),
        Path(__file__),
        Path("docs/local_anonymous_protocol_v72.md"),
    ):
        a[str(f.resolve().relative_to(Path.cwd()))] = live.digest(f)
    return a


def execute():
    cases = live.cases.data(16)
    with (
        patch.object(old, "ROOT", ROOT),
        patch.object(old, "experiment", experiment),
        patch.object(old.live, "data", lambda n: cases),
        patch.object(old.live, "assets", assets),
    ):
        old.execute()


def summary():
    cases = live.cases.data(16)
    out = {}
    for model in old.MODELS:
        with gzip.open(ROOT / (model + ".json.gz")) as fp:
            z = json.load(fp)
        assert (
            z["commit"]
            == live.load(Path("results/v70_local") / (model + ".json"))["commit"]
        )
        it = iter(v for r in z["rows"] for v in r["raw"].values())
        rows = experiment(cases, lambda batch: next(it))
        assert json.loads(json.dumps(rows)) == z["rows"] and next(it, None) is None
        details = [
            stats.score(i, c, r["record"])
            for i, (r, c) in enumerate(zip(rows, cases, strict=True))
        ]
        out[model] = dict(
            primary=stats.summarize(details),
            rows=details,
            vote_cue=sum(
                p["reason"] == REASONS[0]
                for r in rows
                for p in r["record"]["packet"].values()
            ),
        )
    return out


if __name__ == "__main__":
    execute()
    live.dump(ROOT / "summary.json", summary())
