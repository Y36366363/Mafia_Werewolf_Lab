"""Generate small standalone SVG charts from the frozen v70 summaries."""

from html import escape
import json
from pathlib import Path

FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif"
PALETTE = ("#297F83", "#B44D39", "#546CA0")


def chart(title, subtitle, legend, groups, tagline):
    height = 176 + 128 * len(groups)

    def text(x, y, s, size=16, color="#182F46", weight=400):
        return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(s)}</text>'

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" role="img">',
        f"<title>{escape(title)}</title>",
        f"<desc>{escape(subtitle)}</desc>",
        f'<rect width="960" height="{height}" fill="#FAFBFC" rx="12"/>',
        f'<g font-family="{FONT}">',
        text(32, 41, title, 24, weight=650),
        text(32, 72, subtitle, 16, "#41576B"),
    ]
    for i, label in enumerate(legend):
        x = 34 + 300 * i
        svg.extend(
            [
                f'<rect x="{x}" y="96" width="13" height="13" fill="{PALETTE[i]}" rx="2"/>',
                text(x + 23, 108, label),
            ]
        )
    for j, (label, values) in enumerate(groups):
        y = 130 + j * 128
        svg.append(text(34, y + 57, label, 17, weight=600))
        for k, (n, d) in enumerate(values):
            assert 0 <= n <= d and d > 0
            w = 535 * n / d
            v = y + 32 * k
            svg.extend(
                [
                    f'<rect x="223" y="{v}" width="535" height="21" rx="3" fill="#E8EEF2"/>',
                    f'<rect x="223" y="{v}" width="{w:.2f}" height="21" rx="3" fill="{PALETTE[k]}"/>',
                    text(774, v + 16, f"{n}/{d}   {n/d:.1%}", 15),
                ]
            )
    svg.extend([text(32, height - 25, tagline, 15, "#41576B"), "</g>", "</svg>"])
    return "\n".join(svg) + "\n"


def generate():
    table = json.loads(Path("results/v70_matched/summary.json").read_text())
    a = table["results"]
    rows = [
        (
            label,
            [(a["ally"][h][m], table["active"]) for m in ("actor", "ally", "police")],
        )
        for label, h in [
            ("联合追刀", "joint"),
            ("追投票者", "watch"),
            ("追被投者", "recipient"),
        ]
    ]
    knife = chart(
        "同一张队友票，匪方改变追刀方式后谁会中刀？",
        "固定首日放逐对象，比较 337 个投队友的局面。每条横轴均从 0 到 100%。",
        ["出手警察被刀", "被投警察被刀", "任意警察被刀"],
        rows,
        "第三项包含前两项和其他警察。该组取自首死警且首验匪的开局，不能代表所有牌局。",
    )
    d = json.loads(Path("results/v70_models/summary.json").read_text())
    rows = []
    for model in ("gemini", "deepseek"):
        for fmt, hint in (("letters", "字母"), ("seats", "座号")):
            r = d[model]["all"][fmt]
            n = r["n"] * 4
            name = "Gemini" if model == "gemini" else "DeepSeek"
            rows.append(
                (
                    name + " · " + hint,
                    [(round(r[m] * n), n) for m in ("repeat", "order", "social")],
                )
            )
    bias = chart(
        "换序造成的选择变化有多大？",
        "每次只改变一项，按实际选择的座位比较。每条横轴均从 0 到 100%。",
        ["同提示重复时不同", "交换候选时不同", "展示前票时不同"],
        rows,
        "每局贡献四次配对。字母组同时交换了座位与字母的对应关系，座号组只交换显示次序。",
    )
    return {"ally_risk_v70.svg": knife, "choice_bias_v70.svg": bias}


if __name__ == "__main__":
    for name, data in generate().items():
        (Path("docs") / name).write_text(data)
