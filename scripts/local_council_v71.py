"""Offline, constrained communication using local v70 checkpoints."""

import os, gzip, json
from pathlib import Path
from itertools import product
from scripts import council_v71 as live

ROOT = Path("results/v71_local")
MODELS = ("t5-small", "distilbert-base-uncased")
B = (0, 1)


def stimuli(c, rot, p, mode, order, packet, mask):
    def seat(x):
        return str(1 + (x + rot) % 16) if x is not None else "none"

    d = c["public"]
    targets = [x["target"] for x in c["paths"]]
    votes = dict(d["votes"][0])

    def speech(t):
        return ", ".join(
            m["kind"] + (" " + seat(m["target"]) if m["target"] is not None else "")
            for m in d["speech"]
            if m["speaker"] == t and m["context"] == "day"
        )

    def proposal(q, why):
        t = packet[q]["choice"]
        text = seat(q) + " chose " + seat(t)
        if why:
            reason = (
                "vote for " + seat(votes[t])
                if packet[q]["reason"] == "vote"
                else "speech (" + speech(t) + ")"
            )
            text += " because their " + reason + " suggests police"
        return text + ". "

    text = (
        "Night 2. You are mafia "
        + seat(p)
        + ". Mafia: "
        + ", ".join(map(seat, d["mafia"]))
        + ". Alive: "
        + ", ".join(map(seat, d["alive"]))
        + ". Find police to help mafia win. Public votes: "
        + ", ".join(seat(a) + " for " + seat(t) for a, t in d["votes"][0])
        + ". "
    )
    if mode == "evidence":
        t = packet[p]["choice"]
        text += (
            seat(t)
            + " said: "
            + speech(t)
            + ". I chose "
            + seat(t)
            + " because their "
            + mask
            + " suggests police."
        )
        return text, ["vote", "speech"]
    if mode != "propose":
        text += proposal(p, True)
        if mode != "solo":
            for q in c["voters"]:
                if q != p:
                    text += proposal(q, mode == "reasons")
    order_targets = targets[:: 1 - 2 * order]
    text += " ".join(seat(t) + " said: " + speech(t) + "." for t in order_targets)
    text += (
        " Eliminate "
        + " or ".join(map(seat, order_targets))
        + "? My choice is "
        + mask
        + "."
    )
    return text, list(map(seat, targets))


def experiment(cases, score):
    rows = []
    for i, c in enumerate(cases):
        for rot in range(16):
            packet = {}
            record = dict(case=i, rotation=rot, packet=packet)
            for mode in ("propose", "evidence", *live.MODES):
                jobs = list(product(c["voters"], [0] if mode == "evidence" else B))
                values = score(
                    [stimuli(c, rot, p, mode, o, packet, "MASKTOKEN") for p, o in jobs]
                )
                raw = {p: [] for p in c["voters"]}
                for (p, o), v in zip(jobs, values, strict=True):
                    raw[p].append(v)
                record[mode] = raw
                for p in c["voters"]:
                    if mode == "propose":
                        packet[p] = dict(choice=pick(c, rot, raw[p]))
                    if mode == "evidence":
                        packet[p]["reason"] = (
                            "vote" if raw[p][0][0] >= raw[p][0][1] else "speech"
                        )
            rows.append(record)
    return rows


def pick(c, rot, values):
    return max(
        zip(c["paths"], zip(*values)),
        key=lambda z: (sum(z[1]), -((z[0]["target"] + rot) % 16)),
    )[0]["target"]


def execute():
    os.environ.update(
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false"
    )
    import torch, transformers
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM, AutoModelForMaskedLM

    torch.set_num_threads(3)
    cases = live.data(8)
    assets = live.assets()
    for p in (Path(__file__), Path("docs/local_council_protocol_v71.md")):
        assets[str(p.resolve().relative_to(Path.cwd()))] = live.digest(p)
    ROOT.mkdir(exist_ok=False)
    live.dump(
        ROOT / "freeze.json",
        dict(
            assets=assets,
            models=MODELS,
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
            for x in ["vote", "speech", *map(str, range(1, 17))]
        }
        assert all(len(v) == 1 for v in ids.values())
        assert (
            model.config._commit_hash
            == live.load(Path("results/v70_local") / (name + ".json"))["commit"]
        )

        def score(batch):
            encoded = tok(
                [t.replace("MASKTOKEN", mask) for t, _ in batch],
                padding=True,
                return_tensors="pt",
            )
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
            return [
                [r[ids[x][0]].item() for x in ans]
                for (_, ans), r in zip(batch, logits, strict=True)
            ]

        f = ROOT / (name + ".json.gz")
        with torch.inference_mode(), gzip.GzipFile(str(f), "wb", mtime=0) as fp:
            results = experiment(cases, score)
            fp.write(
                json.dumps(
                    dict(commit=model.config._commit_hash, ids=ids, rows=results)
                ).encode()
            )
        files[f.name] = live.digest(f)
        print(name, len(results), flush=True)
        del model
    live.dump(ROOT / "manifest.json", files)


if __name__ == "__main__":
    execute()
