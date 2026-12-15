"""Render the exploratory regret comparison from the archived point estimates and bounds."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

RESULTS = Path(__file__).resolve().parent / "results"


def plot():
    blocks = json.loads((RESULTS / "regret_v58.json").read_text())["blocks"]
    labels = {"N": "Baseline", "B": "Ballot", "P": "Nomination", "M": "Matching"}
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(5.2, 2.65), layout="constrained")
    for night, offset, marker, color in [("position", 0.14, "o", "#194b76"),
                                         ("uniform", -0.14, "s", "#b44d19")]:
        data = blocks[night]["maximum_regret"]
        for i, key in enumerate(labels):
            point = data[key]["pp"]
            low, high = data[key]["ci_pp"]
            ax.errorbar(point, 3 - i + offset, xerr=[[point - low], [high - point]],
                        fmt=marker, color=color, markersize=4.5, capsize=3, linewidth=1.4,
                        label=night.title() if i == 0 else None)
    ax.set(yticks=range(3, -1, -1), yticklabels=list(labels.values()), ylim=(-0.49, 3.52),
           xlim=(-0.12, 3.8), xlabel="Maximum regret (percentage points)")
    ax.set_axisbelow(True)
    ax.xaxis.set_major_locator(MultipleLocator(0.5))
    ax.grid(axis="x", color="#dadee3", linewidth=0.6)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=2, frameon=False,
              borderaxespad=0, handletextpad=0.35)
    fig.savefig(RESULTS / "regret_v58.pdf", metadata={"CreationDate": None})
    plt.close(fig)


if __name__ == "__main__":
    plot()
