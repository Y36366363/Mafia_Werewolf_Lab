"""Check paired outcomes, including the numbers displayed in all six tables."""

from collections import Counter
import gzip
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

from reproduce import ROOT, W, R, compare, execute, integrity, sha

sys.path.insert(0, str(ROOT / "scripts"))


def read(path):
    if path.suffix == ".gz":
        with gzip.open(path) as f:
            return json.load(f)
    return json.loads(path.read_text())


def check_inputs():
    for folder in [ROOT / f"results/v{i}" for i in range(41, 51)] + sorted(
        (ROOT / R).glob("v[56]?")
    ):
        data = read(folder / "freeze.json")
        for name, h in data["assets"].items():
            if folder.parent == ROOT / R:
                assert sha(folder / "source" / name) == h, name
            if name != "scripts/verify_countervote_components_v51.py":
                assert sha(ROOT / name) == h, name
        for name, h in data.get("parents", data.get("parent", {})).items():
            assert sha(ROOT / name) == h, name
        if "parent_sha256" in data:
            assert sha(ROOT / data["config"]["parent_freeze"]) == data["parent_sha256"]
    for i, v in enumerate((51, 52, 54, 55, 56, 57, 59, 60)):
        cfg = read(ROOT / W / f"experiment_v{v}.json")
        frozen = read(ROOT / R / f"v{v}/freeze.json")
        assert frozen["config"] == cfg and frozen["phase"] == "holdout"
        assert cfg["holdout"] == dict(
            seed_start=244000000 + 2000000 * i, n=16384 if i == 7 else 8192
        )


def rebuild(v):
    folder = ROOT / R / f"v{v}"
    script = next((ROOT / "scripts").glob(f"*_v{v}.py"))
    runner = importlib.import_module(script.stem)
    cfg = read(folder / "freeze.json").get("config")
    if v == 53:
        rows = read(folder / "paths.json.gz")
        keys = tuple(read(ROOT / W / "experiment_v51.json")["arms"])
        result = runner.summarize(rows, keys)
    elif v == 52:
        result = runner.summarize(
            read(folder / "screen.json.gz"), read(folder / "pairs.json.gz")
        )
    else:
        rows = read(folder / "openings.json.gz")
        result = runner.summarize(rows, cfg["modes"] if v == 54 else cfg)
    result = json.loads(json.dumps(result))
    compare(result, read(folder / "summary.json"), f"v{v}")
    return result


def pp(e, places=3):
    return " ".join(f"{x*100:.{places}f}" for x in [e["mean"], *e["ci_simultaneous"]])


def appendix(s, audit):
    lines = []
    for night, data in s[54].items():
        for op, a in data["opponents"].items():
            c, r = a["coverage"], a["all_openings"]
            counts = [c["survives"]["count"], c["eligible"]["count"]]
            wins = [r["wins"][k] for k in ("neutral", "ballot_only", "challenge")]
            lines.append(
                " ".join(
                    map(
                        str,
                        [
                            "T4",
                            night,
                            op,
                            *counts,
                            *wins,
                            pp(r["effects"]["ballot_only_minus_neutral"], 2),
                            pp(r["effects"]["bundled_minus_neutral"], 2),
                        ],
                    )
                )
            )
    for night, block in s[59]["blocks"].items():
        for op, data in block["process"].items():
            e = block["effects"]["g_" + op]
            lines.append(
                " ".join(
                    map(
                        str,
                        [
                            "T5",
                            night,
                            op,
                            data["M0"]["wins"],
                            data["M1"]["wins"],
                            e["histogram"]["1"],
                            e["histogram"]["-1"],
                            pp(e),
                        ]
                        + ([pp(block["effects"]["D"])] if op == "combined" else []),
                    )
                )
            )
    for night, block in s[60]["blocks"].items():
        for other, e in block["effects"].items():
            limits = audit["selective"][night + "_combined"]["M2_minus_" + other][
                "signed_sensitivity_pp"
            ]
            lines.append(
                f'T6 {night} {other} {pp(e["ballot"])} {pp(e["D"])} '
                + " ".join(f"{x:.3f}" for x in limits)
            )
    return "\n".join(lines) + "\n"


def cases():
    r = ROOT / R
    row = next(x for x in read(r / "v53/paths.json.gz") if x["seed"] == 244000146)
    result = {
        "244000146": {
            arm: row["arms"][arm]["days"][-1]["end"]["mafia"]
            for arm in ("always_ballot_only", "always_challenge")
        }
    }
    assert list(result["244000146"].values()) == [1, 3]
    records = read(r / "v60/cases.json.gz")
    for key, seed, exits in [("gain", 258000187, [7, 12]), ("loss", 258002653, [3, 9])]:
        case = records["position_" + key + "_M1"]
        assert case["seed"] == seed
        result[str(seed)] = {}
        for name, target in zip(("M1", "M2"), exits):
            game = case["games"][name]
            assert game["exit"] + 1 == target
            rounds = [
                dict(
                    Counter(
                        str(i + 1) if i is not None else "abstain"
                        for i in e["payload"].values()
                    )
                )
                for e in game["events"]
                if e["day"] == 2 and e["event"] in ("votes", "pk_votes")
            ]
            result[str(seed)][name] = dict(
                rounds=rounds, eliminated=target, win=game["win"]
            )
    assert result["258000187"]["M2"]["rounds"] == [
        {"4": 5, "12": 5, "7": 3},
        {"12": 10, "4": 3},
    ]
    return result


def figures(out):
    from workshop.countervotes.figures.export_data import export

    source = ROOT / W / "figures"
    assert export() == (source / "estimates.tex").read_text()
    if not out:
        return "Figure data verified."
    for f in source.glob("*.tex"):
        shutil.copyfile(f, out / f.name)
    (out / "estimates.tex").write_text(export())
    tex = shutil.which("pdflatex")
    if sys.platform == "darwin" and Path("/Library/TeX/texbin/pdflatex").is_file():
        tex = "/Library/TeX/texbin/pdflatex"
    if not tex:
        return "Figure sources generated. PDF build skipped (pdfLaTeX unavailable)."
    with tempfile.TemporaryDirectory() as tmp:
        for f in sorted(out.glob("fig*.tex")):
            cmd = [
                tex,
                "-no-shell-escape",
                "-halt-on-error",
                "-interaction=nonstopmode",
                "-output-directory=" + tmp,
                f.name,
            ]
            p = subprocess.run(
                cmd, cwd=out, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            )
            if p.returncode:
                print(p.stdout.decode(errors="replace")[-700:])
                return "Figure sources generated. PDF build incomplete. Check TeX packages."
            pdf = f.with_suffix(".pdf")
            shutil.copyfile(Path(tmp) / pdf.name, pdf)
    return "Three figure PDFs generated."


def check(analysis=False):
    start = time.monotonic()
    out = ROOT / "outputs"
    if analysis:
        for directory in ("tables", "figures", "estimates"):
            (out / directory).mkdir(parents=True, exist_ok=True)

    def save(name, value):
        if analysis:
            (out / "estimates" / (name + ".json")).write_text(
                json.dumps(value, indent=2) + "\n"
            )

    check_inputs()
    print("Frozen assets and eight seed blocks verified.", flush=True)
    results = {}
    for name, file in (
        ("audit_evidence", "evidence_checks"),
        ("audit_regret_v58", "regret_v58"),
        ("audit_selective_v60", "v60_decisions"),
        ("audit_fallback_votes", "v59_votes"),
        ("audit_holdouts", "holdout_checks"),
        ("audit_v55_transitions", "v55_transitions"),
        ("audit_manuscript_results", "manuscript_checks"),
        ("power_v60", "power_v60"),
    ):
        data = json.loads(execute(ROOT, W / (name + ".py")))
        reference = read(ROOT / R / (file + ".json"))
        if name == "audit_manuscript_results":
            reference.pop("position_challenges_on_N")
        compare(data, reference, name)
        results[name] = data
        save(file, data)
    assert (
        sum(
            x.get("openings", 0) for x in results["audit_evidence"]["archives"].values()
        )
        == 73728
    )
    print("Nine archive manifests, paired audits and regret verified.", flush=True)
    stats = {}
    for v in (52, 53, 54, 55, 56, 57, 59, 60):
        stats[v] = rebuild(v)
        save(f"v{v}", stats[v])
    save("cases", cases())
    extra = appendix(stats, results["audit_evidence"])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        execute(ROOT, "analysis/export.py", str(tmp))
        shutil.copyfile(ROOT / "analysis/reproduce.py", tmp / "estimates.py")
        main = execute(ROOT, tmp / "estimates.py")
        if analysis:
            for f in tmp.glob("*.csv"):
                shutil.copyfile(f, out / "estimates" / f.name)
    assert main.strip() == (ROOT / "analysis/expected.txt").read_text().strip()
    assert extra == (ROOT / "analysis/appendix.txt").read_text()
    note = figures(out / "figures" if analysis else None)
    if analysis:
        for key in ("T1", "T2", "T3", "T4", "T5", "T6", "F2", "F3", "Sec"):
            text = [
                line
                for line in (main + extra).splitlines()
                if line.startswith(key + " ")
            ]
            assert text
            (out / "tables" / (key + ".txt")).write_text("\n".join(text) + "\n")
    report = (
        f"PASS: 73,728 openings, six tables, 32 plot estimates, runoff and case checks.\n"
        f"{note}\nElapsed {time.monotonic()-start:.1f}s\n" + main + extra
    )
    print(report)
    if analysis:
        (out / "verification_report.txt").write_text(report)


if __name__ == "__main__":
    integrity()
    check()
