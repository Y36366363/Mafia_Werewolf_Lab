"""Recompute the main tables, figure estimates and Day 2 runoff counts."""

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from itertools import product
import numpy as np
from scipy.stats import binomtest


def read(name, n):
    data = np.genfromtxt(
        Path(__file__).with_name(name + ".csv"), names=True, delimiter=",", dtype=int
    )
    assert np.array_equal(data["opening"], np.arange(n))
    assert all(np.isin(data[k], [0, 1]).all() for k in data.dtype.names[1:])
    return data


def exact(k, n, error):
    if n == 0:
        return (0.0, 1.0)
    interval = binomtest(int(k), int(n)).proportion_ci(1 - error, method="exact")
    return (interval.low, interval.high)


def signed(delta, family, magnitude=1):
    lo = hi = 0.0
    for k in range(1, magnitude + 1):
        up = exact(sum(delta >= k), len(delta), 0.05 / family)
        down = exact(sum(delta <= -k), len(delta), 0.05 / family)
        lo += up[0] - down[1]
        hi += up[1] - down[0]
    return 100 * np.array([delta.mean(), lo, hi])


def rectangle(delta):
    wins = sum(delta == 1)
    losses = sum(delta == -1)
    total = wins + losses
    d = exact(total, len(delta), 0.05 / 4 * 0.2)
    p = exact(wins, total, 0.05 / 4 * 0.8)
    corners = [rate * (2 * share - 1) for rate, share in product(d, p)]
    return wins, losses, 100 * np.array([delta.mean(), min(corners), max(corners)])


def show(label, values):
    vals = [
        Decimal(str(float(v))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        for v in values
    ]
    print(label, f"{vals[0]} [{vals[1]},{vals[2]}]")


def main():
    a = read("protected", 2712)
    for s in ("original", "imitation"):
        print("T1", s, "N B M", *(a[s + "_" + r].sum() for r in "NBM"))
    for left, right in ["BN", "MN", "MB"]:

        def diff(s):
            return a[s + "_" + left] - a[s + "_" + right]

        orig, imit = diff("original"), diff("imitation")
        for tag, delta in [
            ("original", orig),
            ("imitation", imit),
            ("change", orig - imit),
        ]:
            show(
                f"T1 {tag} {left}-{right}",
                signed(delta, 24, 2 if tag == "change" else 1),
            )

    sel = read("selective", 16384)
    for night in ("position", "uniform"):
        b = read(night, 8192)

        def gap(s, r, t):
            return b[s + "_" + r] - b[s + "_" + t]

        show(
            f"T2 {night} B",
            signed(gap("ballot", "M", "B") - gap("combined", "M", "B"), 8, 2),
        )
        show(
            f"T2 {night} P",
            signed(gap("nomination", "M", "P") - gap("original", "M", "P"), 8, 2),
        )
        scripts = ["original", "ballot", "nomination", "combined"]
        for s in scripts:
            for r in "BPM":
                show(f"F2 {night} {s} {r}", signed(gap(s, r, "N"), 32))
        for r in "NBPM":
            choices = [
                signed(gap(s, t, r), 96) for s in scripts for t in "NBPM" if t != r
            ]
            show(f"F3 {night} {r}", np.max([np.zeros(3)] + choices, axis=0))

        def col(field):
            return sel[night + "_" + field]

        print("T3", night, "M0 M1 M2", *(col(r).sum() for r in ["M0", "M1", "M2"]))
        for rule in ["M0", "M1"]:
            g, l, ci = rectangle(col("M2") - col(rule))
            show(f"T3 {night} M2-{rule} {g}/{l}", ci)
        new = (col("runoff2") == 1) & (col("runoff1") == 0)
        gain = col("M2") > col("M1")
        same = col("M2") == col("M1")
        print(
            "Sec 8.4",
            night,
            "triggered",
            sum(col("trigger")),
            "new runoffs",
            sum(new),
            "new among gains",
            sum(new & gain),
            "of",
            sum(gain),
            "unchanged among new",
            sum(new & same),
        )


if __name__ == "__main__":
    main()
