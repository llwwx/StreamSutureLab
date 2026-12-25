"""Generate an editable SVG and high-resolution PNG from bundled fixture reports.
Run from any directory: python assets/render_demo.py (requires matplotlib).
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


GOOD = load("safe-report.json")
BAD = load("broken-report.json")
BG = "#F2F5F4"
INK = "#152B35"
MUTED = "#5F727B"
LINE = "#D8E3E1"
TEAL = "#147D75"
RED = "#C64C45"
PALE = "#E2F1ED"
ROSE = "#F9E7E3"
WHITE = "#FFFFFF"
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 12,
        "svg.fonttype": "none",
        "axes.unicode_minus": False,
    }
)
fig = plt.figure(figsize=(12, 7), facecolor=BG)


def tx(x, y, s, size=12, color=INK, weight="normal", ha="left", family="DejaVu Sans"):
    fig.text(
        x,
        y,
        str(s),
        fontsize=size,
        color=color,
        fontweight=weight,
        ha=ha,
        va="center",
        fontfamily=family,
    )


def box(x, y, w, h, bg=WHITE, edge=LINE):
    fig.add_artist(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.008,rounding_size=0.013",
            transform=fig.transFigure,
            fc=bg,
            ec=edge,
            lw=1,
            zorder=-1,
        )
    )


def layout(name, headline, subtitle, index):
    fig.add_artist(Rectangle((0, 0.986), 1, 0.014, transform=fig.transFigure, fc=TEAL, ec="none"))
    tx(0.051, 0.94, "AI RELIABILITY / " + name, 11, TEAL, "bold")
    tx(0.95, 0.94, index + "   •   V0.2.0", 10, MUTED, "bold", "right")
    tx(0.05, 0.862, headline, 29, INK, "bold")
    tx(0.05, 0.795, subtitle, 13, MUTED)
    box(0.05, 0.16, 0.58, 0.57)
    box(0.658, 0.16, 0.292, 0.57)
    tx(0.05, 0.085, "CONTROLLED FIXTURE  /  ACTUAL LOCAL RESULTS", 10, MUTED, "bold")
    tx(0.95, 0.085, "No model/API benchmark claims", 10, MUTED, ha="right")


def chart(x=0.09, y=0.245, w=0.50, h=0.40):
    ax = fig.add_axes([x, y, w, h], facecolor=WHITE)
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(LINE)
    ax.tick_params(color=LINE, labelcolor=MUTED, labelsize=11, length=0)
    ax.grid(axis="y", color=LINE, lw=0.8)
    ax.set_axisbelow(True)
    return ax


def panel_title(s):
    tx(0.075, 0.682, s, 13, INK, "bold")


def right(title, big, desc, checks):
    tx(0.682, 0.682, title.upper(), 11, MUTED, "bold")
    tx(0.682, 0.608, big, 31, RED, "bold")
    tx(0.682, 0.54, desc, 12, INK, "bold")
    y = 0.445
    for status, label in checks:
        color = TEAL if status == "PASS" else RED if status == "FAIL" else MUTED
        tx(0.684, y, status, 10, color, "bold")
        tx(0.684, y - 0.044, label, 11, INK)
        y -= 0.102


def arrow(x1, y1, x2, y2, color=MUTED):
    fig.add_artist(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            transform=fig.transFigure,
            color=color,
            arrowstyle="-|>",
            mutation_scale=13,
            lw=1.3,
        )
    )


def finish():
    fig.savefig(ROOT / "assets" / "fixture-chart.svg", facecolor=BG)
    svg = ROOT / "assets" / "fixture-chart.svg"
    svg.write_text(
        "\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n",
        encoding="utf-8",
    )
    fig.savefig(ROOT / "assets" / "demo.png", dpi=180, facecolor=BG)
    plt.close(fig)


layout(
    "StreamSutureLab",
    "Never execute a broken tool stream.",
    "Responses API fixture: reconstruct arguments, then verify terminal events.",
    "04",
)
panel_title("Captured function-call sequence")
src = load("responses-safe.json")
bad = load("responses-broken-report.json")
good = load("responses-safe-report.json")
labels = [
    "ITEM ADDED",
    "ARG DELTA 1",
    "ARG DELTA 2",
    "ARGS DONE",
    "ITEM DONE",
    "COMPLETED",
]
xs = np.linspace(0.083, 0.552, 6)
for i, (x, label) in enumerate(zip(xs, labels)):
    c = RED if i == 2 else TEAL
    bg = ROSE if i == 2 else PALE
    box(x, 0.475, 0.071, 0.105, bg)
    tx(x + 0.035, 0.54, str(i + 1), 15, c, "bold", "center")
    tx(x + 0.035, 0.445, label.replace(" ", "\n", 1), 8, MUTED, "bold", "center")
    if i < 5:
        arrow(x + 0.071, 0.525, xs[i + 1], 0.525)
tx(0.078, 0.365, "Removed in negative control: ARG DELTA 2", 12, RED, "bold")
tx(
    0.078,
    0.302,
    "Expected arguments: " + json.dumps(src["expected"][0]["args"]),
    12,
    INK,
    family="DejaVu Sans Mono",
)
tx(
    0.078,
    0.253,
    "Reconstructed: " + json.dumps(bad["calls"][0]["args"]),
    12,
    RED,
    family="DejaVu Sans Mono",
)
right(
    "Detected findings",
    str(len(bad["issues"])),
    "Dropped argument fragment",
    [
        ("PASS", "Intact Responses fixture"),
        ("FAIL", "Delta ≠ arguments.done"),
        ("FAIL", "Delta ≠ output_item.done"),
    ],
)

finish()
