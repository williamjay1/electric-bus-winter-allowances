"""Draw the three manuscript figures from the archived result tables.

Run python draw_figures.py in the package root. By default, the script writes
vector PDF, editable SVG and native 1,200 dpi PNG files to the figures folder.
"""
import argparse
from itertools import combinations
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.text import Text
import numpy as np
import pandas as pd
import scienceplots  # registers the SciencePlots styles

WIDTH = 6.9
BLUE = "#00547B"
RUST = "#AB451D"
INK = "#151515"
SLATE = "#617683"
GUIDE = "#D2D9DC"
FONTS = {f.name for f in fontManager.ttflist}
FONT = next(f for f in ("Arial", "Liberation Sans", "DejaVu Sans") if f in FONTS)


def configure():
    plt.style.use(["science", "nature"])
    plt.rcParams.update({
        "font.family": FONT, "font.size": 9.5, "text.usetex": False,
        "figure.dpi": 180, "figure.facecolor": "white", "axes.facecolor": "white",
        "savefig.bbox": None, "savefig.facecolor": "white", "savefig.dpi": 1200,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "svg.hashsalt": "monthly-reports", "axes.labelsize": 9.5,
        "axes.labelpad": 6, "axes.linewidth": .65, "axes.edgecolor": INK,
        "axes.spines.right": False, "axes.spines.top": False, "axes.grid": False,
        "xtick.top": False, "ytick.right": False, "xtick.direction": "out",
        "ytick.direction": "out", "xtick.minor.visible": False,
        "ytick.minor.visible": False, "xtick.labelsize": 9, "ytick.labelsize": 9,
        "xtick.major.size": 3, "ytick.major.size": 3, "xtick.major.pad": 4,
        "ytick.major.pad": 4, "xtick.major.width": .65, "ytick.major.width": .65,
        "legend.frameon": False, "legend.fontsize": 9.25, "lines.solid_capstyle": "butt",
        "text.color": "black", "axes.labelcolor": "black", "xtick.color": "black",
        "ytick.color": "black", "axes.unicode_minus": True,
    })


def header(ax, tag, title):
    ax.set_title(f"({tag})  {title}", loc="left", fontsize=10.4,
                 weight="bold", color="black", pad=10)


def key(fig, handles, labels):
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.5, .99),
               ncol=len(labels), handlelength=1.65, handletextpad=.6,
               borderaxespad=.12, columnspacing=2.2)


def case_plot(root, decisions):
    reports = pd.read_csv(root / "results/report_totals.csv")
    history = reports.query(
        "city == 'Goettingen' and bus == 368 and mo == '2023-10'"
    ).sort_values("allowance")
    score, = decisions.query(
        "city == 'Goettingen' and bus == 368 and month == '2023-11' and ratio == 9"
    ).itertuples()
    assert history.allowance.tolist() == [score.qa, score.qc] == [11, 13]
    assert (history.n == score.prior_n).all() and score.prior_n == 10
    assert (history.t == score.prior_total).all() and score.prior_total == 98.5
    assert score.n == 81 and history.u.tolist() == [2.5, 0]
    # Both allowances exceed the monthly mean. Individual scoring adds
    # the mean excess above each allowance, at a shortfall ratio of 9:1.
    mean = (history.allowance.to_numpy() - score.prior_total / score.prior_n) / (1 + score.ratio)
    individual = mean + history.u.to_numpy() / score.prior_n
    later = np.array([score.A_loss, score.C_loss])

    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.82),
                             gridspec_kw={"width_ratios": [1.73, 1]})
    fig.subplots_adjust(left=.105, right=.985, bottom=.15, top=.742, wspace=.16)
    groups = [
        ("A", "October 2023", ["Monthly mean", "10 individual trips"], [mean, individual]),
        ("B", "November 2023", ["81 individual trips"], [later]),
    ]
    for i, (ax, (tag, title, labels, pairs)) in enumerate(zip(axes, groups)):
        header(ax, tag, title)
        x = np.arange(len(labels))
        for j in range(2):
            bars = ax.bar(x + (j - .5) * .30, np.array(pairs)[:, j], width=.242,
                          color=BLUE if j == 0 else "white", edgecolor=BLUE if j == 0 else INK,
                          linewidth=.95, zorder=2)
            ax.bar_label(bars, fmt="%.3f", padding=3.5, fontsize=9.35)
        ax.set_xticks(x, labels)
        ax.tick_params(axis="x", length=0, pad=6)
        ax.set_xlim((-.5, 1.5) if i == 0 else (-.578, .578))
        ax.set_ylim(0, .855)
        ax.set_yticks([0, .2, .4, .6, .8], ["0", "0.2", "0.4", "0.6", "0.8"])
        if i == 0:
            ax.set_ylabel("Mean loss (SOC points)")
        else:
            ax.spines["left"].set_visible(False)
            ax.tick_params(axis="y", left=False, labelleft=False)
    key(fig, [Patch(fc=BLUE, ec=BLUE), Patch(fc="white", ec=INK, lw=.95)],
        ["Allowance of 11 SOC points", "Allowance of 13 SOC points"])
    return fig


def counts_plot(decisions):
    rows = decisions.query("ratio == 9 and b > a").copy()
    rows["share"] = 100 * rows.clipped_total / ((rows.b - rows.a) * rows.prior_n)
    rows["upper"] = 100 * rows.h_low / rows.prior_n
    rows["lower"] = 100 * rows.h_high / rows.prior_n
    assert (rows.lower <= rows.share + 1e-8).all() and (rows.share <= rows.upper + 1e-8).all()
    assert len(rows) == 185
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 3.42),
                             gridspec_kw={"width_ratios": [91, 67, 45]})
    fig.subplots_adjust(left=.098, right=.98, bottom=.171, top=.78, wspace=.115)
    groups = [
        ("A", "Smaller (91)", "small", 91, [1, 30, 60, 91]),
        ("B", "Open (64)", "undecided", 64, [1, 20, 40, 64]),
        ("C", "Larger (30)", "large", 30, [1, 10, 20, 30]),
    ]
    ticks = [0, 1, 5, 10, 20, 40, 60, 80, 100]
    for i, (ax, (tag, title, rule, n, ranks)) in enumerate(zip(axes, groups)):
        sub = rows[rows.count_rule == rule].sort_values(["share", "upper", "lower", "city", "bus", "month"])
        assert len(sub) == n
        header(ax, tag, title)
        x = np.arange(1, n + 1)
        # One transformation across all panels. Tick labels retain percentages.
        ax.set_xlim(-.35, n + 1.35)
        ax.set_xticks(ranks)
        ax.set_ylim(-.3, 10.15)
        ax.set_yticks(np.sqrt(ticks), [str(t) for t in ticks])
        ax.spines["left"].set_bounds(0, 10)
        if i == 0:
            ax.set_ylabel("Share of prior observations (%)")
        else:
            ax.spines["left"].set_visible(False)
            ax.tick_params(axis="y", labelleft=False, left=False)
        for t in [0, 20, 40, 60, 80, 100]:
            ax.axhline(np.sqrt(t), color=GUIDE, lw=.4, zorder=.5)
        ax.vlines(x, np.sqrt(sub.lower), np.sqrt(sub.upper), lw=.68, color=SLATE, zorder=1)
        ax.axhline(np.sqrt(10), color=RUST, lw=1, ls=(0, (4, 2.5)), zorder=2)
        ax.scatter(x, np.sqrt(sub.share), marker="o", s=1.87 ** 2,
                   facecolors=BLUE, edgecolors="none", zorder=3)
    fig.text(.539, .028, "Decision rank within each group", ha="center", va="bottom")
    key(fig, [Line2D([], [], lw=1.1, color=SLATE),
              Line2D([], [], marker="o", ms=4, color=BLUE, ls="none"),
              Line2D([], [], ls=(0, (4, 2.5)), color=RUST, lw=1)],
        ["Count bounds", "Fractional count per observation", "10% threshold"])
    return fig


def sensitivity_plot(root):
    ratios = pd.read_csv(root / "TRR/report/report_summary.csv").query(
        "city == 'Hamburg'").sort_values("ratio")
    months = pd.read_csv(root / "TRR/ops/output/ops_month_contrasts.csv").query(
        "city == 'Hamburg' and sample == 'main' and method == 'matched_by_capacity'"
    ).sort_values("month")
    assert ratios.ratio.tolist() == [1, 3, 4, 9, 19]
    assert months.month.tolist() == ["2022-11", "2022-12", "2023-01", "2023-02", "2023-03", "2023-04"]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.96))
    fig.subplots_adjust(left=.078, right=.916, bottom=.213, top=.768, wspace=.48)
    groups = [
        ("A", "Monthly mean comparison", ratios.reduction_pct.to_numpy(),
         [f"{r}:1" for r in ratios.ratio]),
        ("B", "Matched by capacity at 9:1", months.saving_pct.to_numpy(),
         ["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"]),
    ]
    for ax, (tag, title, values, names) in zip(axes, groups):
        header(ax, tag, title)
        yy = np.arange(len(values))[::-1]
        ax.set(ylim=(-.57, len(values) - .43), xlim=(-2.65, 12.35))
        ax.set_yticks(yy, names)
        ax.set_xticks([-2, 0, 4, 8, 12])
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0, pad=5, labelsize=9.4)
        ax.axvline(0, zorder=1, lw=.7, color=INK)
        for tick in (4, 8, 12):
            ax.axvline(tick, lw=.4, color=GUIDE, zorder=.5)
        for y, value in zip(yy, values):
            tie = abs(value) < 1e-9
            color = INK if tie else BLUE if value > 0 else RUST
            marker = "s" if tie else "o" if value > 0 else "D"
            ax.plot([0, value], [y, y], color=color, lw=1.35, zorder=2)
            ax.plot(value, y, marker=marker, markersize=4.75, markeredgewidth=1,
                    markeredgecolor=color, markerfacecolor="white" if tie or value < 0 else color,
                    ls="none", zorder=3)
            label = "0.00" if tie else f"{value:.2f}".replace("-", "−")
            ax.text(1.194, y, label, ha="right", va="center", fontsize=9.3,
                    transform=ax.get_yaxis_transform())
        ax.set_xlabel("Reduction in mean loss (%)")
    key(fig, [Line2D([], [], lw=0, marker=m, ms=5, mec=c, mfc=fc, mew=1)
              for m, c, fc in [("o", BLUE, BLUE), ("D", RUST, "white"), ("s", INK, "white")]],
        ["Lower loss with record scores", "Higher loss with record scores", "Equal loss"])
    return fig


def export(fig, stem, raster):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    texts = []
    for item in fig.findobj(Text):
        if not item.get_visible() or not item.get_text().strip():
            continue
        box = item.get_window_extent(renderer)
        if min(box.width, box.height) <= 0:
            continue
        assert item.get_fontsize() * 6.5 / WIDTH >= 8
        assert fig.bbox.contains(*box.p0) and fig.bbox.contains(*box.p1), item.get_text()
        texts.append((item.get_text(), box))
    for (first, bbox), (second, other) in combinations(texts, 2):
        assert not bbox.overlaps(other), (first, second)
    print(f"{stem.name}: {len(texts)} text elements checked; font {FONT}")
    fig.savefig(stem.with_suffix(".pdf"), metadata={"CreationDate": None})
    fig.savefig(stem.with_suffix(".svg"), metadata={"Date": None})
    if raster:
        fig.savefig(stem.with_suffix(".png"), dpi=1200)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--vectors-only", action="store_true")
    args = parser.parse_args()
    configure()
    out = args.out or args.root / "figures"
    out.mkdir(exist_ok=True, parents=True)
    decisions = pd.read_csv(args.root / "TRR/report/report_decisions.csv")
    plots = [case_plot(args.root, decisions), counts_plot(decisions), sensitivity_plot(args.root)]
    for i, figure in enumerate(plots, start=1):
        export(figure, out / f"Figure{i}", not args.vectors_only)


if __name__ == "__main__":
    main()
