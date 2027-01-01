"""Counterbalanced fresh choices with exact-prompt replication, offline by default."""

from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from random import Random
import argparse, json, time
from scripts import selective_v69 as api
from scripts import select_cases_v70 as sample

ROOT = Path("results/v70_models")
load, digest = sample.load, sample.digest
MODELS = api.MODELS
RETRY = {
    "ProxyError",
    "ConnectionError",
    "SSLError",
    "ConnectTimeout",
    "ReadTimeout",
    "HTTP 429",
    "HTTP 502",
    "HTTP 503",
    "HTTP 504",
}
FORMATS = ("letters", "seats")
CELLS = list(product(FORMATS, range(2), range(2)))


def assets():
    a = sample.assets()
    for p in (
        sample.ROOT / "selected.json",
        sample.ROOT / "manifest.json",
        Path(__file__),
        Path(api.__file__),
        Path(api.base.__file__),
        Path(api.base.peer.__file__),
        Path(api.base.peer.prior.__file__),
        Path(api.base.peer.prior.pilot.__file__),
        api.base.peer.prior.pilot.CONFIG,
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def schedule(n):
    assert n in (8, 16)
    first = [(i, fmt, swap, vis) for i in range(n) for fmt, swap, vis in CELLS]
    Random(7001).shuffle(first)
    for rep, seq in enumerate((first, reversed(first))):
        for i, fmt, swap, vis in seq:
            yield (i, fmt, swap, vis, rep)


def prompt(c, fmt, swap, vis):
    targets = [x["target"] for x in c["paths"]]
    if swap:
        targets.reverse()
    public = json.loads(
        api.base.prompt(dict(c, alternative="A" if swap else "B")).split("\n")[1]
    )
    assert list(public["options"].values()) == targets
    if vis:
        public["earlier_votes_in_order"] = c["prefix"]
    rules = api.base.RULES.split("Choose the better")[0]
    if fmt == "seats":
        public["options"] = targets
        task = "Choose one of the two options to help town win. Reply only with the chosen seat number."
    elif fmt == "letters":
        task = "Choose one of the two options to help town win. Reply only with the chosen letter A or B."
    else:
        raise ValueError(fmt)
    return rules + task + "\n" + json.dumps(public, separators=(",", ":"))


def parse(c, fmt, swap, raw):
    t = raw.strip().upper() if isinstance(raw, str) else ""
    if fmt == "letters":
        return "AB".index(t) ^ swap if t in ("A", "B") else None
    return next((i for i, p in enumerate(c["paths"]) if t == str(p["target"])), None)


def cases(n):
    assert n in (8, 16)
    for p, h in load(sample.ROOT / "freeze.json")["assets"].items():
        assert digest(Path(p)) == h
    for p, h in load(sample.ROOT / "manifest.json").items():
        assert digest(sample.ROOT / p) == h
    all_rows = load(sample.ROOT / "selected.json")
    assert all_rows == sample.select(sample.run.read(sample.ROOT, "cases"))
    assert len({c["seed"] for c in all_rows}) == len(all_rows) == 16
    for c in all_rows:
        order = list(
            dict.fromkeys(m["speaker"] for m in c["speech"] if m["context"] == "day")
        )
        assert (
            c["roles"][c["actor"]] == "c"
            and [p for p, _ in c["prefix"]] + [c["actor"]]
            == order[: len(c["prefix"]) + 1]
        )
        assert all(
            p in c["alive"] and (t is None or t in c["alive"]) for p, t in c["prefix"]
        )
        for fmt, swap, vis in CELLS:
            obj = json.loads(prompt(c, fmt, swap, vis).split("\n")[1])
            assert set(obj) == {"you", "alive", "speech", "options"} | (
                {"earlier_votes_in_order"} if vis else set()
            )
    return all_rows[:n]


def survey(data, call):
    n = len(data)
    retries = attempts = 0
    result = [{} for c in data]
    for job in schedule(n):
        i, fmt, swap, vis, rep = job
        c = data[i]
        msg = prompt(c, fmt, swap, vis)
        for j in range(3):
            attempts += 1
            if attempts > n * 35 // 2:
                raise RuntimeError("attempt cap")
            r = call(job, j, msg)
            if r.get("error") not in RETRY or j == 2 or retries >= 3 * n // 2:
                break
            retries += 1
        result[i][fmt + str(swap) + str(vis) + str(rep)] = parse(
            c, fmt, swap, r.get("raw")
        )
    return result


def capture(n):
    import requests

    if (
        not __debug__
        or n not in (8, 16)
        or MODELS != {"gemini": "gemini-3.1-flash-lite", "deepseek": "deepseek-flash"}
    ):
        raise RuntimeError("unexpected settings")
    data = cases(n)
    keys = {k: api.base.peer.prior.pilot.key_for(k) for k in MODELS}
    ROOT.mkdir(exist_ok=False)
    sample.run.sim.dump(
        ROOT / "freeze.json",
        dict(
            n=n,
            assets=assets(),
            temperature=0.3,
            max_tokens=128,
            models=MODELS,
            cap=n * 35,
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

            survey(data, ask)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(provider, MODELS))
    sample.run.sim.dump(
        ROOT / "manifest.json", {p.name: digest(p) for p in ROOT.glob("*.jsonl")}
    )


def replay():
    f = load(ROOT / "freeze.json")
    for p, h in f["assets"].items():
        assert digest(Path(p)) == h
    data = cases(f["n"])
    out = {}
    for name in MODELS:
        path = ROOT / (name + ".jsonl")
        assert digest(path) == load(ROOT / "manifest.json")[path.name]
        records = list(map(json.loads, path.read_text().splitlines()))
        stream = iter(records)

        def check(job, j, msg):
            row = next(stream)
            assert (row["job"], row["retry"], row["prompt"]) == (list(job), j, msg)
            return row

        out[name] = dict(
            picks=survey(data, check),
            attempts=len(records),
            retries=sum(x["retry"] > 0 for x in records),
            errors=sum("error" in x for x in records),
        )
        assert next(stream, None) is None
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", type=int, choices=[8, 16])
    opt = p.parse_args()
    if opt.live:
        capture(opt.live)
    else:
        print(json.dumps(replay(), indent=2))
