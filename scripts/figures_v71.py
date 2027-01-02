"""Non-network report figure from archived, order-balanced votes."""

from pathlib import Path
from xml.sax.saxutils import escape
from scripts import analyze_council_v71 as study


def generate():
    source = study.load(study.live.ROOT / "summary.json")
    extra = study.load(study.live.ROOT / "minority.json")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="684" viewBox="0 0 1200 684" role="img" aria-labelledby="title desc">',
        '<title id="title">Three mafia seats and one shared decision</title>',
        '<desc id="desc">For both providers all complete councils keep the fixed proposal majority after seeing peer choices. Adding reasons changes no team decision.</desc>',
        '<rect width="1200" height="684" fill="#f8fafb"/>',
    ]

    def text(x, y, s, size=16, color="#162940", align="start", weight=400):
        svg.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-family="Helvetica, Arial, sans-serif" font-weight="{weight}" text-anchor="{align}" font-size="{size}">{escape(str(s))}</text>'
        )

    def box(x, y, w, h, fill):
        svg.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}"/>'
        )

    text(
        34,
        36,
        "V71   /   NIGHT 2     •     4 POLICE   4 MAFIA   8 CIVILIANS",
        14,
        "#20645e",
        weight=700,
    )
    text(34, 78, "Does sharing reasons change the majority?", 32, weight=700)
    text(
        34,
        108,
        "Each cell shows the share of option orders in which the three-seat majority selects the winning target.",
        18,
        "#425773",
    )
    for offset, name, label in [
        (34, "gemini", "Gemini"),
        (618, "deepseek", "DeepSeek"),
    ]:
        entries = {r["seed"]: r for r in extra[name]["rows"]}
        text(offset, 153, label, 22, weight=700)
        text(
            offset + 550,
            151,
            str(len(entries)) + " complete deals",
            16,
            "#50617b",
            "end",
        )
        cols = ["Seed", "Initial", "Fixed", "Solo", "Choices", "Reasons"]
        for j, h in enumerate(cols):
            text(
                offset + (0 if j == 0 else 90 * j + 55),
                187,
                h,
                15,
                "#52627b",
                "middle" if j else "start",
                600,
            )
        for i, c in enumerate(source[name]["cases"]):
            k = c["seed"]
            z = entries.get(k)
            y = 200 + i * 44
            text(offset, y + 24, k, 16)
            if z:
                vals = [
                    z["initial_order_win"],
                    int(z["majority"] == z["win"]),
                    *[c["metrics"][m]["win"] for m in study.live.MODES],
                ]
            else:
                vals = [None] * 5
            for j, v in enumerate(vals):
                x = offset + 103 + 90 * j
                fill = {
                    None: "#e7ecf1",
                    0: "#f6dcd0",
                    0.25: "#f8eada",
                    0.5: "#e6e7d7",
                    0.75: "#a2dad0",
                    1: "#10675e",
                }[v]
                box(x, y, 84, 38, fill)
                text(
                    x + 42,
                    y + 25,
                    "–" if v is None else str(round(100 * v)) + "%",
                    17,
                    "#ffffff" if v == 1 else "#1a3345",
                    "middle",
                    600,
                )
    box(34, 570, 1132, 94, "#e8eef4")
    text(
        53,
        598,
        "Initial averages all eight proposer order assignments. Fixed is the one proposal packet used in every revision.",
        16,
    )
    text(
        53,
        623,
        "Revisions average all eight voter order assignments. Choices adds peer votes. Reasons also adds their justifications.",
        16,
    )
    text(
        53,
        648,
        "Only winner-changing deals were sampled. A dash marks an invalid packet. Order assignments are repeated measures.",
        16,
    )
    return "\n".join(svg + ["</svg>", ""])


if __name__ == "__main__":
    Path("docs/council_v71.svg").write_text(generate())
