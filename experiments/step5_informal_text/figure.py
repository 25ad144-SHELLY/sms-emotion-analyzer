"""Draw reports/figure.png from reports/results.json."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPORTS = Path(__file__).parent / "reports"
INK, MUTED, GRID = "#1f2430", "#626a7c", "#e3e6ee"
BLUE, ORANGE, GREY = "#2a78d6", "#d9622b", "#9aa1b1"
r = json.loads((REPORTS / "results.json").read_text(encoding="utf-8"))
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": GRID})
fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.32})

rows = [("stretch_key", "ST1", "Deciding word stretched\n(ST1)"), ("stretch_any", "ST1", "Random word stretched\n(ST1)"),
        ("stretch_light", "ST2", "One extra letter\n(ST2)"), ("gdrop", "SL2", "“feelin” for “feeling”\n(SL2)"),
        ("vowels", "SL2", "Vowels dropped\n(SL2)")]
for i, (cond, rule, _) in enumerate(rows):
    t = r["conditions"][cond]
    x0, x1, clean = t["BASE"]["macro_f1"], t[rule]["macro_f1"], t["clean_macro_f1_same_rows"]
    a.plot([x0, x1], [i, i], color=GRID, lw=5, zorder=1, solid_capstyle="round")
    a.plot([clean, clean], [i - 0.28, i + 0.28], color=INK, lw=1.5, zorder=2, label="Original text" if i == 0 else None)
    a.scatter(x0, i, s=70, color=GREY, zorder=3, label="Altered, no rule" if i == 0 else None)
    a.scatter(x1, i, s=70, color=BLUE, zorder=4, label="Altered, with rule" if i == 0 else None)
a.set(yticks=range(len(rows)), yticklabels=[x[2] for x in rows], xlim=(0.15, 0.95), xlabel="Macro F1 on altered training rows")
a.invert_yaxis()
a.set_title("What each rule restores", loc="left", weight="semibold", pad=30)
a.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncols=3, frameon=False, handletextpad=0.4, columnspacing=1.4)
a.grid(axis="x", color=GRID, zorder=0)

base = r["emoji"]["baseline_accuracy"]
b.axhline(base, color=GREY, lw=2)
b.text(0.995, base - 0.014, "Emoji ignored", color=MUTED, ha="right")
for rule, color in (("EM1", ORANGE), ("EM3", BLUE)):
    e = r["emoji"][rule]
    yes, no, q = e["emoji_agree"]["accuracy"], e["emoji_other"]["accuracy"], e["break_even_agreement"]
    line = lambda s: s * yes + (1 - s) * no  # noqa: E731
    b.plot([0.3, 1], [line(0.3), line(1)], color=color, lw=2)
    b.scatter(q, base, s=60, color=color, zorder=5, edgecolor="white", linewidth=1.5)
    b.annotate(f"{q:.0%}", (q, base), xytext=(0, 9), textcoords="offset points", ha="right", weight="semibold")
b.text(0.52, 0.782, "Always use\nthe emoji (EM1)", color=INK, ha="left", va="center")
b.text(0.36, 0.858, "Only when the text\nis unsure (EM3)", color=INK, ha="left", va="center")
b.set(xlim=(0.3, 1), ylim=(0.73, 1), xlabel="Share of emoji that match the message's label", ylabel="Accuracy")
b.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, 0))
b.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, 0))
b.set_title("Emoji help only if they usually match the label", loc="left", weight="semibold", pad=30)
b.grid(color=GRID, zorder=0)
for ax in (a, b):
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
fig.savefig(REPORTS / "figure.png", dpi=150, bbox_inches="tight", facecolor="white")
