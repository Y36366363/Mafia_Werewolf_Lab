"""Offline exact two-option decoding under independent label and order randomization."""

from itertools import product
from pathlib import Path
import gzip, json, os
from scripts import replication_v70 as live

ROOT = Path("results/v70_local")
MODELS = ("t5-small", "distilbert-base-uncased")
B = (0, 1)


def design():
    for case, rotation, vis, order, label in product(
        range(16), range(16), B, B, (-1, 0, 1)
    ):
        yield case, rotation, vis, order, label


def stimulus(c, rotation, vis, order, label, mask):
    def seat(i):
        return str(1 + (i + rotation) % 16)

    speech = []
    for m in c["speech"]:
        who = seat(m["speaker"])
        kind = m["kind"]
        if kind == "report":
            assert m["verdict"]
            msg = "accuses " + seat(m["target"])
        elif kind == "nominate":
            msg = "nominates " + seat(m["target"])
        elif kind in ("civilian", "pass"):
            msg = "claims civilian" if kind == "civilian" else "passes"
        else:
            raise ValueError(kind)
        speech.append(who + " " + msg)
    targets = [seat(p["target"]) for p in c["paths"]]
    answers = targets if label < 0 else ["AB"[label], "BA"[label]]
    choices = [
        t if label < 0 else answers[i] + " = " + t for i, t in enumerate(targets)
    ]
    text = (
        "Day 1. Four police and eight civilians want to eliminate four mafia before all police die. "
        "Players can bluff. Most votes eliminates, ties go to a runoff. "
        "You are civilian "
        + seat(c["actor"])
        + ". Alive: "
        + ", ".join(seat(i) for i in c["alive"])
        + ". Last words then public speech: "
        + "; ".join(speech)
        + ". "
    )
    if vis:
        text += (
            "Earlier votes: "
            + "; ".join(seat(p) + " for " + seat(t) for p, t in c["prefix"])
            + ". "
        )
    text += (
        "Vote to help town. Choose "
        + ("a seat" if label < 0 else "a letter")
        + " from "
        + choices[order]
        + " or "
        + choices[1 - order]
        + ". My vote is "
        + mask
        + "."
    )
    return text, answers


def assets():
    a = live.sample.assets()
    for p in (
        Path(__file__),
        Path(live.__file__),
        live.sample.ROOT / "selected.json",
        Path("docs/local_bias_protocol_v70.md"),
    ):
        a[str(p.resolve().relative_to(Path.cwd()))] = live.digest(p)
    return a


def execute():
    os.environ.update(
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false"
    )
    import torch, transformers
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM, AutoModelForMaskedLM

    torch.set_num_threads(3)
    cases = live.cases(16)
    ROOT.mkdir(exist_ok=False)
    a = assets()
    live.sample.run.sim.dump(
        ROOT / "freeze.json",
        dict(
            assets=a,
            models=MODELS,
            temperature=0.3,
            torch=torch.__version__,
            transformers=transformers.__version__,
        ),
    )
    files = {}
    for name in MODELS:
        t5 = name == MODELS[0]
        tok = AutoTokenizer.from_pretrained(name, local_files_only=True)
        cls = AutoModelForSeq2SeqLM if t5 else AutoModelForMaskedLM
        model = cls.from_pretrained(name, local_files_only=True).eval()
        mask = "<extra_id_0>" if t5 else tok.mask_token
        mid = tok.convert_tokens_to_ids(mask)
        ids = {
            x: tok.encode(x, add_special_tokens=False)
            for x in ["A", "B", *map(str, range(1, 17))]
        }
        assert all(len(z) == 1 for z in ids.values())
        path = ROOT / (name + ".jsonl.gz")
        meta = ROOT / (name + ".json")
        live.sample.run.sim.dump(
            meta, dict(commit=model.config._commit_hash, ids=ids, mask=mid)
        )
        jobs = list(design())
        with torch.inference_mode(), gzip.GzipFile(str(path), "wb", mtime=0) as f:
            for i in range(0, len(jobs), 8):
                batch = jobs[i : i + 8]
                ss = [stimulus(cases[j], *args, mask) for j, *args in batch]
                encoded = tok([t for t, _ in ss], padding=True, return_tensors="pt")
                assert encoded.input_ids.shape[1] <= 512
                if t5:
                    prefix = torch.tensor(
                        [[model.config.decoder_start_token_id, mid]] * len(batch)
                    )
                    logits = model(**encoded, decoder_input_ids=prefix).logits[:, 1]
                else:
                    pos = (encoded.input_ids == mid).nonzero()
                    assert len(pos) == len(batch)
                    hidden = model.distilbert(**encoded).last_hidden_state[
                        pos[:, 0], pos[:, 1]
                    ]
                    logits = model.vocab_projector(
                        model.vocab_layer_norm(
                            model.activation(model.vocab_transform(hidden))
                        )
                    )
                for job, (_, ans), row in zip(batch, ss, logits, strict=True):
                    values = [row[ids[x][0]].item() for x in ans]
                    f.write((json.dumps([*job, *values]) + "\n").encode())
                if i % 512 == 0:
                    print(name, i, flush=True)
        files[path.name] = live.digest(path)
        files[meta.name] = live.digest(meta)
        del model
    assert a == assets()
    live.sample.run.sim.dump(ROOT / "manifest.json", files)


if __name__ == "__main__":
    execute()
