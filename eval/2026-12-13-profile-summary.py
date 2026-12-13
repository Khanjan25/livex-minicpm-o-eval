"""Summarise the torch.profiler run into results/tables/profile.md.

    python eval/2026-12-13-profile-summary.py results/raw/runs/profile/H200.json results/tables
"""
import json
import os
import statistics as st
import sys

src, out_dir = sys.argv[1], sys.argv[2]
d = json.load(open(src))
rows = d["rows"][1:]  # chunk 0 carries one-off setup
lines = ["# Where a chunk's time goes, torch.profiler", "",
         f"GPU: {d['gpu']}. Clip: {d['clip']}. Every chunk profiled, chunk 0 left out. "
         "Wall time includes the profiler's own overhead, so compare GPU busy time with the unprofiled compute in summary.md.", "",
         "| chunk type | chunks | profiled wall p50_s | gpu_busy p50_s | kernels p50 | busy share of profiled wall |",
         "|---|---|---|---|---|---|"]
for name, want in (("listening", True), ("speaking", False)):
    rs = [r for r in rows if r["is_listen"] == want]
    lines.append(f"| {name} | {len(rs)} | {st.median(r['wall_s'] for r in rs):.2f} | {st.median(r['gpu_busy_s'] for r in rs):.2f} | "
                 f"{st.median(r['kernels'] for r in rs):.0f} | {st.median(r['gpu_busy_s'] / r['wall_s'] for r in rs):.2f} |")
lines += ["", "## Top ops in speaking chunks by CPU time", "", "| op | calls | self_cpu_s | self_gpu_s |", "|---|---|---|---|"]
lines += [f"| {t['op']} | {t['calls']} | {t['self_cpu_s']} | {t['self_gpu_s']} |" for t in d["top_ops_speaking"][:12]]
open(os.path.join(out_dir, "profile.md"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines[:9]))
