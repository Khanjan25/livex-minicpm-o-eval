"""Draw the report charts from the lean run and comparison outputs.

Usage:
    python eval/charts.py results/raw results/tables report/figures
"""

import csv
import json
import os
import statistics as st
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def pct(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def speed_chart(raw, out):
    """Median compute per 1 s chunk, listening vs speaking, pooled over each batch's runs."""
    batches = [("speed-A100", "A100 80GB"), ("speed-H100", "H100"), ("suite-L40S", "L40S"), ("speed-H100-compile", "H100 +\ntorch.compile")]
    listen, speak = [], []
    for b, _ in batches:
        lis, spk = [], []
        d = os.path.join(raw, "runs", b)
        for run in sorted(os.listdir(d)):
            p = os.path.join(d, run, "chunks.jsonl")
            if not os.path.exists(p):
                continue
            rows = [json.loads(x) for x in open(p)][1:]  # chunk 0 includes warm-up
            lis += [r["total_s"] for r in rows if r["is_listen"]]
            spk += [r["total_s"] for r in rows if not r["is_listen"]]
        listen.append(st.median(lis))
        speak.append(st.median(spk))
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=200)
    x = range(len(batches))
    w = 0.36
    b1 = ax.bar([i - w / 2 - 0.01 for i in x], listen, w, color=BLUE, label="while the user talks (model listening)")
    b2 = ax.bar([i + w / 2 + 0.01 for i in x], speak, w, color=ORANGE, label="while the model talks (generating speech)")
    for bars in (b1, b2):
        for r in bars:
            ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 0.02, f"{r.get_height():.2f}", ha="center", va="bottom", fontsize=8, color=INK)
    ax.axhline(1.0, color=INK, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(-0.45, 1.02, "Above this line the model falls behind live speech", ha="left", va="bottom", fontsize=8, color=INK)
    ax.set_xticks(list(x), [n for _, n in batches])
    ax.set_ylabel("seconds of GPU work per\n1 second of conversation (median)", color=INK2, fontsize=8)
    ax.set_ylim(0, 1.6)
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=1)
    ax.set_title("Can each GPU keep up with a live conversation? (MiniCPM-o)", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "compute-per-chunk.png"))
    plt.close(fig)
    return dict(zip([n for _, n in batches], zip(listen, speak)))


def long_chart(raw, tables, out):
    """Context size and slowest chunks per minute, sliding window off vs context mode."""
    runs = [("long_session__default__off__s0", "default setting", ORANGE), ("long_session__default__context__s0", "context mode", BLUE)]
    kv = {r[0]: [] for r in runs}
    for row in csv.DictReader(open(os.path.join(tables, "long_session.csv"))):
        if row["run_id"] in kv:
            kv[row["run_id"]].append((int(row["minute"]), int(row["kv_len_end"])))
    p95 = {}
    for rid, _, _ in runs:
        rows = [json.loads(x) for x in open(os.path.join(raw, "runs", "suite-L40S", rid, "chunks.jsonl"))]
        p95[rid] = [(m + 1, pct([r["total_s"] for r in rows[m * 60:(m + 1) * 60]], 95)) for m in range((len(rows) + 59) // 60)]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(8, 3.4), dpi=200)
    for rid, name, c in runs:
        xs, ys = zip(*kv[rid])
        a1.plot(xs, [y / 1000 for y in ys], color=c, linewidth=2, marker="o", markersize=5)
        a1.text(xs[-1] + 0.12, ys[-1] / 1000, name, color=INK, fontsize=8, va="center")
        xs, ys = zip(*p95[rid])
        a2.plot(xs, ys, color=c, linewidth=2, marker="o", markersize=5)
    a1.set_title("Conversation memory (thousand tokens)", loc="left", fontsize=10, color=INK)
    a2.set_title("GPU seconds per 1 s of talk, slowest 5%, L40S", loc="left", fontsize=10, color=INK)
    a1.set_xlim(0.7, 7.2)
    for a in (a1, a2):
        a.set_xlabel("minute of session", color=INK2, fontsize=9)
        a.set_xticks([1, 2, 3, 4, 5])
        style(a)
    a2.legend([plt.Line2D([], [], color=c, linewidth=2) for _, _, c in runs], [n for _, n, _ in runs], frameon=False, fontsize=8, loc="upper left")
    fig.suptitle("Five-minute session (MiniCPM-o). By default its memory keeps growing and answers fall apart from minute 2.5", x=0.01, ha="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "long-session.png"))
    plt.close(fig)
    return p95


def compare_chart(tables, out):
    """Median reply time by clip group, MiniCPM-o vs the cascade, from compare.md's measured
    real-time A100 table (MiniCPM-o on the cascade's terms)."""
    lines = open(os.path.join(tables, "compare.md")).read().split("\n")
    i = next(k for k, l in enumerate(lines) if l.startswith("| clips |") and "minicpm_e2e_p50_s" in l)
    hdr = [h.strip() for h in lines[i].strip("|").split("|")]
    rows = []
    for l in lines[i + 2:]:
        if not l.startswith("|"):
            break
        rows.append(dict(zip(hdr, [c.strip() for c in l.strip("|").split("|")])))
    rows = [r for r in rows if r["cascade_wall_p50_s"] and r["minicpm_e2e_p50_s"] and "noise" not in r["clips"].lower()]
    names = [r["clips"] for r in rows]
    mc = [float(r["minicpm_e2e_p50_s"]) for r in rows]
    cc = [float(r["cascade_wall_p50_s"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7, 3.4), dpi=200)
    x = range(len(rows))
    w = 0.36
    b1 = ax.bar([i - w / 2 - 0.01 for i in x], mc, w, color=ORANGE, label="MiniCPM-o 4.5")
    b2 = ax.bar([i + w / 2 + 0.01 for i in x], cc, w, color=BLUE, label="cascade: VAD, Whisper, Qwen3-VL-8B, Kokoro")
    for bars in (b1, b2):
        for r in bars:
            ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 0.02, f"{r.get_height():.2f}", ha="center", va="bottom", fontsize=8, color=INK)
    ax.set_xticks(list(x), names)
    ax.set_ylabel("median wait for a reply (s)", color=INK2, fontsize=9)
    ax.set_ylim(0, 2.6)
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="upper right", ncol=2)
    ax.set_title("Same A100, same clips, timed in real time. The cascade replies about 1 s sooner", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "cascade-vs-minicpm.png"))
    plt.close(fig)


if __name__ == "__main__":
    raw, tables, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    print(speed_chart(raw, out))
    print(long_chart(raw, tables, out))
    compare_chart(tables, out)
