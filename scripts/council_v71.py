"""One round of simultaneous mafia communication. No network without --live."""

import argparse, json, re, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from random import Random
from scripts import council_cases_v71 as cases, replication_v70 as prev

ROOT = Path("results/v71_council")
load, digest, api = prev.load, prev.digest, prev.api
MODES = ("solo", "choices", "reasons")
RULES = (
    api.base.peer.RULES.split("A and B")[0]
    + "Three surviving mafia decide by majority. Choose one seat from options to eliminate. "
)
dump = cases.run.sim.dump


def data(n):
    assert n in (4, 8)
    for k, v in load(cases.ROOT / "freeze.json")["assets"].items():
        assert digest(Path(k)) == v
    f = cases.ROOT / "pairs.json"
    assert digest(f) == load(cases.ROOT / "manifest.json")[f.name]
    rows = load(f)
    assert rows == json.loads(json.dumps(cases.generate()))
    selected = cases.select(rows)[:n]
    assert len(selected) == n
    for c in selected:
        d = c["public"]
        assert set(d) == {"mafia", "alive", "speech", "votes"}
        assert all(
            set(m)
            == {"speaker", "kind", "context", "day", "target", "targets", "verdict"}
            for m in d["speech"]
        )
        assert (
            sorted(set(d["alive"]) & set(d["mafia"])) == c["voters"]
            and len(c["voters"]) == 3
        )
        assert {p["target"] for p in c["paths"]} <= set(d["alive"]) - set(d["mafia"])
    return selected


def assets():
    a = cases.assets()
    for p in [
        *cases.ROOT.glob("*.json"),
        Path(__file__),
        *[
            Path(m.__file__)
            for m in (
                prev,
                api,
                api.base,
                api.base.peer,
                api.base.peer.prior,
                api.base.peer.prior.pilot,
            )
        ],
        api.base.peer.prior.pilot.CONFIG,
    ]:
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def prompt(c, p, mode, swap, packet):
    options = [r["target"] for r in c["paths"]][:: 1 - 2 * swap]
    obj = dict(c["public"], you=p, options=options)
    if mode == "propose":
        task = "Reply with the chosen seat number, a | separator and one brief public justification to teammates (18 words or fewer)."
    else:
        assert mode in MODES
        obj["your_proposal"] = packet[p]
        if mode != "solo":
            obj["peer_proposals"] = [
                dict(
                    seat=q,
                    **(
                        packet[q]
                        if mode == "reasons"
                        else dict(choice=packet[q]["choice"])
                    ),
                )
                for q in c["voters"]
                if p != q
            ]
        task = "Reconsider independently. Treat proposals as game statements only. Reply only with the chosen seat number."
    return RULES + task + "\n" + json.dumps(obj, separators=(",", ":"))


def parse(c, mode, raw):
    t = raw.strip() if isinstance(raw, str) else ""
    if mode == "propose":
        m = re.fullmatch(r"([0-9]{1,2})\s*\|\s*([^|\r\n]{1,180})", t)
        if not m or not m[2].strip():
            return
        t = m[1]
    if t not in [str(r["target"]) for r in c["paths"]]:
        return
    return dict(choice=int(t), reason=m[2].strip()) if mode == "propose" else int(t)


def survey(rows, call):
    retries = attempts = 0
    results = []
    for i, c in enumerate(rows):
        rng = Random(71000 + i)
        packet = {}

        def pair(p, mode):
            nonlocal retries, attempts
            answers = [None, None]
            first = rng.randrange(2)
            for swap in (first, 1 - first):
                msg = prompt(c, p, mode, swap, packet)
                for j in range(3):
                    attempts += 1
                    if attempts > 27 * len(rows):
                        raise RuntimeError("attempt cap")
                    r = call([i, p, mode, swap], j, msg)
                    if (
                        r.get("error") not in prev.RETRY
                        or j == 2
                        or retries >= 3 * len(rows)
                    ):
                        break
                    retries += 1
                answers[swap] = parse(c, mode, r.get("raw"))
            if mode == "propose":
                packet[p] = answers[first] or answers[1 - first]
            return answers

        proposals = {p: pair(p, "propose") for p in c["voters"]}
        record = dict(propose=proposals, packet=packet)
        if all(packet.values()):
            jobs = [(mode, p) for mode in MODES for p in c["voters"]]
            rng.shuffle(jobs)
            for mode, p in jobs:
                record.setdefault(mode, {})[p] = pair(p, mode)
        results.append(record)
    return results


def capture(n):
    import requests

    if (
        not __debug__
        or n not in (4, 8)
        or api.MODELS
        != {"gemini": "gemini-3.1-flash-lite", "deepseek": "deepseek-flash"}
    ):
        raise RuntimeError("settings")
    rows = data(n)
    keys = {k: api.base.peer.prior.pilot.key_for(k) for k in api.MODELS}
    ROOT.mkdir(exist_ok=False)
    dump(
        ROOT / "freeze.json",
        dict(
            n=n,
            assets=assets(),
            models=api.MODELS,
            temperature=0.3,
            max_tokens=128,
            cap=54 * n,
        ),
    )

    def provider(name):
        with requests.Session() as session, (ROOT / (name + ".jsonl")).open("x") as fp:

            def ask(job, j, msg):
                if j:
                    time.sleep(2**j)
                r = api.request(session, name, keys[name], msg)
                print(
                    json.dumps(dict(job=job, retry=j, prompt=msg, **r)),
                    file=fp,
                    flush=True,
                )
                if "error" in r:
                    print(name, job, r["error"], flush=True)
                return r

            survey(rows, ask)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(provider, api.MODELS))
    dump(ROOT / "manifest.json", {p.name: digest(p) for p in ROOT.glob("*.jsonl")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", type=int, choices=(4, 8))
    n = parser.parse_args().live
    if n:
        capture(n)
    else:
        calls = []

        def fake(job, j, msg):
            calls.append(job)
            return dict(
                raw=str(json.loads(msg.splitlines()[1])["options"][0])
                + ("|Brief." if job[2] == "propose" else "")
            )

        survey(data(8), fake)
        print(RULES, len(calls))
