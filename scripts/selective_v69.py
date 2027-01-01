"""One-shot live capture, offline replay by default. Never transmit private state."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, json, time
from scripts import deliberation_v68 as base
from scripts import select_cases_v69 as sample

digest, load = sample.digest, sample.load
ROOT = Path("results/v69_models")
MODELS = base.MODELS
SETTINGS = dict(
    providers=MODELS, temperature=0.3, max_tokens=128, cap_each=120, retry_each=24
)
GROUPS = ("ordinary_pass", "imitation", "ordinary_reject", "imitation")


def assets():
    a = sample.assets()
    for p in (
        sample.ROOT / "manifest.json",
        sample.ROOT / "selected.json",
        Path(__file__),
        Path(base.__file__),
        Path(base.peer.__file__),
        Path(base.peer.prior.__file__),
        Path(base.peer.prior.pilot.__file__),
        base.peer.prior.pilot.CONFIG,
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = digest(p)
    return a


def cases():
    for k, v in load(sample.ROOT / "freeze.json")["assets"].items():
        assert digest(Path(k)) == v
    for k, v in load(sample.ROOT / "manifest.json").items():
        assert digest(sample.ROOT / k) == v
    data = load(sample.ROOT / "selected.json")
    assert data == sample.select(sample.run.read(sample.ROOT, "cases"))
    assert len(data) == len(set(c["seed"] for c in data)) == 32
    for c in data:
        assert c["roles"][c["actor"]] == "c" and c["actor"] in c["alive"]
        assert all(
            p in c["alive"] and (t in c["alive"] or t is None) for p, t in c["prefix"]
        )
        order = list(
            dict.fromkeys(m["speaker"] for m in c["speech"] if m["context"] == "day")
        )
        assert [p for p, t in c["prefix"]] + [c["actor"]] == order[
            : len(c["prefix"]) + 1
        ]
        for ans, visible in [(None, False), ("A", True), ("B", False)]:
            message = base.prompt(c, ans, visible)
            obj = json.loads(message.split("\n")[1])
            allowed = {"you", "alive", "speech", "options"}
            if ans:
                allowed.add("your_initial")
            if visible:
                allowed.add("earlier_votes_in_order")
            assert set(obj) == allowed
    return data


def request(session, name, key, msg):
    import requests

    model = MODELS[name]
    if name == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": key}
        payload = dict(
            contents=[dict(parts=[dict(text=msg)])],
            generationConfig=dict(temperature=0.3, maxOutputTokens=128),
        )
    elif name == "deepseek":
        url = "https://api.deepseek.com/chat/completions"
        headers = {"Authorization": "Bearer " + key}
        payload = dict(
            model=model,
            messages=[dict(role="user", content=msg)],
            thinking=dict(type="disabled"),
            temperature=0.3,
            max_tokens=128,
        )
    else:
        raise ValueError(name)
    try:
        response = session.post(
            url, headers=headers, json=payload, timeout=(8, 35), allow_redirects=False
        )
        if response.status_code != 200:
            return dict(error=f"HTTP {response.status_code}")
        body = response.json()
        if name == "gemini":
            return dict(
                raw=body["candidates"][0]["content"]["parts"][-1]["text"],
                model=body.get("modelVersion"),
                usage=body.get("usageMetadata"),
            )
        return dict(
            raw=body["choices"][0]["message"]["content"],
            model=body.get("model"),
            usage=body.get("usage"),
        )
    except (
        requests.RequestException,
        ValueError,
        IndexError,
        TypeError,
        KeyError,
    ) as exc:
        return dict(error=type(exc).__name__)


def survey(data, call):
    retries = attempts = 0

    def ask(i, phase, msg):
        nonlocal retries, attempts
        for j in range(3):
            if attempts >= 120:
                raise RuntimeError("request cap")
            attempts += 1
            r = call(i, phase, msg, j)
            if (
                r.get("error")
                not in (
                    "ProxyError",
                    "ConnectionError",
                    "SSLError",
                    "ConnectTimeout",
                    "ReadTimeout",
                    "HTTP 429",
                    "HTTP 502",
                    "HTTP 503",
                    "HTTP 504",
                )
                or retries >= 24
                or j == 2
            ):
                return base.peer.parse(r.get("raw"), 1)
            retries += 1

    rows = []
    for i, c in enumerate(data):
        picks = {"initial": ask(i, "initial", base.prompt(c))}
        initial = picks["initial"]
        if initial:
            for mode in base.order(int(c["visible_first"])):
                picks[mode] = ask(i, mode, base.prompt(c, initial, mode == "visible"))
        # Reuse the v68 path scoring, independent of query order.
        row = base.evaluate([c], lambda idx, mode, msg: picks.get(mode))[0]
        row["group"] = GROUPS[i % 4]
        rows.append(row)
    return rows


def capture():
    import requests

    if not __debug__ or set(MODELS) != {"gemini", "deepseek"}:
        raise RuntimeError("invalid settings")
    data = cases()
    keys = {name: base.peer.prior.pilot.key_for(name) for name in MODELS}
    ROOT.mkdir(exist_ok=False)
    sample.run.sim.dump(ROOT / "freeze.json", dict(assets=assets(), settings=SETTINGS))

    def run(name):
        with requests.Session() as session, (ROOT / (name + ".jsonl")).open("x") as fp:

            def send(i, phase, msg, j):
                if j:
                    time.sleep(2**j)
                r = request(session, name, keys[name], msg)
                print(
                    json.dumps(dict(index=i, phase=phase, prompt=msg, retry=j, **r)),
                    file=fp,
                    flush=True,
                )
                if "error" in r or phase == "initial" and i % 4 == 0:
                    print(name, i, phase, j, r.get("error", "ok"), flush=True)
                return r

            survey(data, send)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(run, MODELS))
    sample.run.sim.dump(
        ROOT / "manifest.json", {p.name: digest(p) for p in ROOT.glob("*.jsonl")}
    )


def summarize(data, rows):
    out = {}
    for group in ("all", "ordinary_pass", "ordinary_reject", "imitation"):
        cases_ = [
            (c, x["detail"])
            for c, x in zip(data, rows, strict=True)
            if x["complete"] and (group == "all" or x["group"] == group)
        ]
        result = {"n": len(cases_)}
        for mode in ("initial", "private", "visible", "credit", "guard"):
            totals = Counter()
            for c, d in cases_:
                effective = mode
                if mode in ("credit", "guard"):
                    allow = not c["pair"][-1][0] if mode == "credit" else c["accepted"]
                    effective = "visible" if allow else "private"
                v = d[effective]
                totals["shown"] += effective == "visible"
                for k in ("alternative", "mafia_exit", "police_exit", "win"):
                    totals[k] += v[k]
                for ref in ("private", "visible", "initial"):
                    totals[ref + "_switch"] += v["choice"] != d[ref]["choice"]
                    totals[ref + "_gain"] += v["win"] > d[ref]["win"]
                    totals[ref + "_loss"] += v["win"] < d[ref]["win"]
            result[mode] = totals
        out[group] = result
    return out


def replay():
    data = cases()
    f = load(ROOT / "freeze.json")
    assert f["settings"] == SETTINGS
    for k, v in f["assets"].items():
        assert digest(Path(k)) == v
    results = {}
    for name in MODELS:
        path = ROOT / (name + ".jsonl")
        assert digest(path) == load(ROOT / "manifest.json")[path.name]
        records = list(map(json.loads, path.read_text().splitlines()))
        stream = iter(records)

        def verify(i, phase, msg, j):
            x = next(stream)
            assert (x["index"], x["phase"], x["prompt"], x["retry"]) == (
                i,
                phase,
                msg,
                j,
            )
            return x

        rows = survey(data, verify)
        assert next(stream, None) is None
        results[name] = dict(
            attempts=len(records),
            retries=sum(r["retry"] > 0 for r in records),
            status=Counter(r.get("error", "ok") for r in records),
            summary=summarize(data, rows),
            rows=rows,
        )
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true")
    if p.parse_args().live:
        capture()
    else:
        print(json.dumps(replay(), indent=2))
