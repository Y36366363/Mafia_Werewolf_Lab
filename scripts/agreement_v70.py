"""Exploratory agreement under independently randomized option displays per model."""

from itertools import product
from statistics import mean
import json
from scripts import analyze_replication_v70 as social

live = social.live


def per_case(c, a, b, fmt, mode):
    v = social.show(c, mode)
    x = social.vector(a, fmt, v)
    y = social.vector(b, fmt, v)
    out = {}
    for key, pairs in (("aligned", list(zip(x, y))), ("separate", list(product(x, y)))):
        out[key + "_agree"] = mean(i == j for i, j in pairs)
        out[key + "_both_win"] = mean(
            i == j and c["paths"][i]["win"] == 1 for i, j in pairs
        )
        out[key + "_both_lose"] = mean(
            i == j and c["paths"][i]["win"] == 0 for i, j in pairs
        )
    return out


def balanced_change(p, fmt):
    h, v = [social.vector(p, fmt, k) for k in (0, 1)]
    delta = [mean(v[j::2]) - mean(h[j::2]) for j in (0, 1)]
    return dict(
        first=delta[0],
        second=delta[1],
        product=delta[0] * delta[1],
        matching_sign=delta[0] * delta[1] > 0,
        opposite_sign=delta[0] * delta[1] < 0,
    )


def analyze():
    rows = live.replay()
    data = live.cases(16)
    both = [
        (c, a, b)
        for c, a, b in zip(
            data, rows["gemini"]["picks"], rows["deepseek"]["picks"], strict=True
        )
        if social.complete(a) and social.complete(b)
    ]
    result = {}
    for fmt in live.FORMATS:
        paired = {
            k: social.summarize([per_case(c, a, b, fmt, k) for c, a, b in both])
            for k in ("hidden", "visible", "credit", "guard")
        }
        agreement = {
            name: social.summarize(
                [balanced_change(p, fmt) for p in x["picks"] if social.complete(p)]
            )
            for name, x in rows.items()
        }
        result[fmt] = dict(paired=paired, changes=agreement)
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2))
