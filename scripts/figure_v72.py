"""One row per complete minority case. Revisions only, never independent orders."""

from pathlib import Path
from scripts import anonymous_v72 as live


def figure():
    z = live.load(live.ROOT / "summary.json")
    groups = [
        (name, [r for r in z[k]["rows"] if r.get("minority")])
        for k, name in [("gemini", "Gemini"), ("deepseek", "DeepSeek")]
    ]
    n = sum(max(1, len(rows)) for _, rows in groups)
    height = 343 + 42 * n
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1140" height="{height}" viewBox="0 0 1140 {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">How often does a lone correct vote survive?</title>',
        '<desc id="desc">Left measures retention by the only initial winner. Right measures a correct majority on the very same deals.</desc>',
        '<rect width="100%" height="100%" fill="#f8fafb"/>',
    ]

    def text(x, y, s, size=16, color="#1e3448", a="start", w=400):
        out.append(
            f'<text x="{x}" y="{y}" font-family="Helvetica, Arial, sans-serif" font-size="{size}" font-weight="{w}" fill="{color}" text-anchor="{a}">{s}</text>'
        )

    text(26, 31, "V72    /    THREE-SEAT MAFIA COUNCIL", 14, "#15685e", w=700)
    text(26, 71, "Keeping a correct vote and winning the majority", 30, w=700)
    text(
        26,
        103,
        "Only complete deals that started with one correct vote. Values average all eight ballot-order combinations.",
        17,
    )
    modes = ["solo", "text", "why", "votes", "both"]
    for j, heading in enumerate(
        ["Original voter stays correct", "Team switches to the winning target"]
    ):
        left = 148 + 492 * j
        text(left, 148, heading, 19, "#15685e" if not j else "#345985", w=700)
        for k, m in enumerate(["Solo", "Neutral", "Reason", "Vote", "Both"]):
            text(left + 45 + 94 * k, 180, m, 16, a="middle", w=700)
    y = 193
    for name, rows in groups:
        text(26, y + 21, name + "   /   " + str(len(rows)) + " deals", 16, w=700)
        y += 33
        if not rows:
            text(26, y + 24, "No eligible deal")
            y += 42
        for r in rows:
            text(26, y + 23, str(r["seed"]) + ("*" if r["filtered"] else ""), 16)
            for j, key in enumerate(["retain", "rescue"]):
                for k, m in enumerate(modes):
                    val = r["minority"][m][key]
                    x = 148 + 492 * j + 94 * k
                    color = "#13776c" if not j else "#305d95"
                    out.append(
                        f'<rect x="{x}" y="{y}" width="89" height="35" rx="5" fill="{color}" fill-opacity="{.06+.94*val}"/>'
                    )
                    text(
                        x + 45,
                        y + 23,
                        f"{100*val:g}%",
                        16,
                        "#fff" if val >= 0.625 else "#112839",
                        "middle",
                        600,
                    )
            y += 42
        y += 5
    text(
        26,
        y + 21,
        "Neutral uses unrelated text. Reason hides both peer votes. Vote hides reasons. Both pairs each vote with its reason.",
        16,
    )
    text(
        26,
        y + 47,
        "* At least one initial reason was replaced by a neutral note during filtering. Repeated solo omitted for space.",
        16,
    )
    return "\n".join(out + ["</svg>", ""])


if __name__ == "__main__":
    Path("docs/minority_v72.svg").write_text(figure())
