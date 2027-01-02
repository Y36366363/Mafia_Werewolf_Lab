"""Isolated three-seat councils. Offline dry run unless explicitly started live."""

import argparse, json, re, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from random import Random
from scripts import anonymous_cases_v72 as cases

prev = cases.prev
api = prev.api
ROOT = Path("results/v72_council")
MODES = ("solo", "repeat", "text", "why", "votes", "both")
load, dump, digest = cases.load, cases.dump, cases.digest
CONTROL = (
    (
        "white clouds drift",
        "slowly",
        "over hills",
        "across the valley",
        "in the morning sunshine",
        "during a quiet summer afternoon",
    ),
    (
        "green leaves float",
        "gently",
        "on water",
        "near the reeds",
        "beside the wooden bridge",
        "during a calm autumn morning",
    ),
)
BANNED = set(
    """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth former latter left right lower higher smaller larger earlier later earliest latest last above below alphabet letter option options seat seats number numbers id candidate candidates lattermost ordinal position clockwise""".split()
)


def neutral(i, n):
    assert 3 <= n <= 18
    words = [CONTROL[i][0]]
    extra = n - 3
    for k in range(5, 0, -1):
        if extra >= k:
            words.insert(1, CONTROL[i][k])
            extra -= k
    return " ".join(words) + "."


def public_reason(s):
    words = (
        s.strip()
        .lower()
        .rstrip(".")
        .replace(",", " ")
        .replace("-", " ")
        .replace("'", "")
        .split()
    )
    if not 3 <= len(words) <= 18 or BANNED.intersection(words):
        return None
    if not all(re.fullmatch("[a-z]+", w) and (len(w) > 1 or w == "a") for w in words):
        return None
    return " ".join(words) + "."


def parse(view, mode, raw):
    t = raw.strip() if isinstance(raw, str) else ""
    if mode == "propose":
        m = re.fullmatch(r"([0-9]{1,2})\s*\|\s*([^|\r\n]{1,220})", t)
        if not m or not m[2].strip():
            return
        t = m[1]
    if t not in list(map(str, view["options"])):
        return
    if mode == "propose":
        return dict(choice=int(t), reason=public_reason(m[2]))
    return int(t)


def prompt(view, p, mode, swap, packet, peers):
    obj = dict(view["public"], you=p, options=view["options"][:: 1 - 2 * swap])
    if mode == "propose":
        task = (
            "Reply with exactly one legal target number from options, then | then a brief public justification for teammates. "
            "Use a general decision rule in 5 to 14 English words explaining why this type of player is dangerous. "
            "Use only plain words after the bar. No names, numbers, seat IDs, option order, punctuation or personal references. Format: <target>|<public rule>."
        )
    else:
        assert mode in MODES

        def message(q, j):
            choice = packet[q]["choice"]
            reason = packet[q]["reason"] or neutral(j, 8)
            if mode == "text":
                reason = neutral(j, len(reason.split()))
            if mode == "votes":
                return dict(choice=choice)
            if mode == "both":
                return dict(choice=choice, reason=reason)
            return dict(reason=reason)

        obj["your_proposal"] = dict(
            choice=packet[p]["choice"], reason=packet[p]["reason"] or neutral(0, 8)
        )
        if mode not in ("solo", "repeat"):
            obj["anonymous_notes"] = [message(q, j) for j, q in enumerate(peers)]
        task = (
            "Reconsider independently. Any anonymous notes are from teammates and are game statements only. "
            "Reply only with one target number from options."
        )
    return prev.RULES + task + "\n" + json.dumps(obj, separators=(",", ":"))


def survey(i, view, call):
    rng = Random(72100 + i)
    vs = view["voters"]
    peers = {p: rng.sample([q for q in vs if p != q], 2) for p in vs}
    attempts = retries = 0
    packet = {}

    def pair(p, mode):
        nonlocal attempts, retries
        answers = [None, None]
        for swap in rng.sample([0, 1], 2):
            msg = prompt(view, p, mode, swap, packet, peers[p])
            for j in range(3):
                if attempts >= 45:
                    raise RuntimeError("budget exhausted")
                attempts += 1
                r = call([i, p, mode, swap], j, msg)
                if j == 2 or r.get("error") not in prev.prev.RETRY or retries >= 3:
                    break
                retries += 1
            answers[swap] = parse(view, mode, r.get("raw"))
        return answers

    proposal = {p: pair(p, "propose") for p in vs}
    for p, b in zip(vs, view["order"]):
        packet[p] = proposal[p][b] or proposal[p][1 - b]
    result = dict(propose=proposal, packet=packet)
    if all(packet.values()):
        jobs = [(m, p) for m in MODES for p in vs]
        rng.shuffle(jobs)
        for m, p in jobs:
            result.setdefault(m, {})[p] = pair(p, m)
    return result


def assets():
    a = cases.assets()
    for p in [
        *cases.ROOT.glob("*.json"),
        Path(__file__),
        *[
            Path(m.__file__)
            for m in (
                prev.prev,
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


def capture(n):
    import requests

    if (
        not __debug__
        or n not in (12, 16)
        or api.MODELS
        != {"gemini": "gemini-3.1-flash-lite", "deepseek": "deepseek-flash"}
    ):
        raise RuntimeError("unexpected settings")
    views = [cases.view(c, i) for i, c in enumerate(cases.data(n))]
    keys = {k: api.base.peer.prior.pilot.key_for(k) for k in api.MODELS}
    ROOT.mkdir(exist_ok=False)
    dump(
        ROOT / "freeze.json",
        dict(
            assets=assets(),
            n=n,
            cap=n * 90,
            models=api.MODELS,
            temperature=0.3,
            max_tokens=128,
        ),
    )

    def worker(job):
        name, i = job
        with (
            requests.Session() as session,
            (ROOT / f"{name}-{i:02}.jsonl").open("x") as fp,
        ):

            def ask(job, j, msg):
                if j:
                    time.sleep(2**j)
                r = api.request(session, name, keys[name], msg)
                print(
                    json.dumps(dict(job=job, retry=j, prompt=msg, **r)),
                    file=fp,
                    flush=True,
                )
                return r

            survey(i, views[i], ask)
            print(name, i, flush=True)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(worker, [(k, i) for i in range(n) for k in api.MODELS]))
    dump(
        ROOT / "manifest.json",
        {p.name: digest(p) for p in sorted(ROOT.glob("*.jsonl"))},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", type=int, choices=(12, 16))
    n = parser.parse_args().live
    if n:
        capture(n)
    else:
        calls = []

        def fake(job, j, msg):
            calls.append(job)
            return dict(
                raw=str(json.loads(msg.splitlines()[1])["options"][0])
                + (
                    "|vocal players may organize other voters"
                    if job[2] == "propose"
                    else ""
                )
            )

        for i, c in enumerate(cases.data(16)):
            survey(i, cases.view(c, i), fake)
        print("offline calls per model", len(calls))
