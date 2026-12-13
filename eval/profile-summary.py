"""Summarise the torch.profiler runs into results/tables/profile.md.

    python eval/profile-summary.py results/raw/runs/profile results/tables

H100.json: one pinned H100, an unprofiled pass, a profiled pass and two passes with
torch.compile in reduce-overhead mode. H200.json: the first run, which Modal moved to
an H200, profiled pass only. Chunk 0 is left out everywhere.
"""
import json
import os
import statistics as st
import sys

src, out_dir = sys.argv[1], sys.argv[2]


def med(xs):
    xs = list(xs)
    return f"{st.median(xs):.3f}" if xs else ""


lines = ["# Where a chunk's time goes", "",
         "GPU busy time is the union of kernel run times from torch.profiler. Profiled wall time includes the profiler's own overhead, "
         "so busy share is computed against the unprofiled pass on the same card.", "",
         "| card | chunk type | unprofiled wall p50_s | profiled gpu_busy p50_s | kernels p50 | busy share | compiled wall p50_s, 2nd pass |",
         "|---|---|---|---|---|---|---|"]
for name in ("H100", "H200"):
    path = os.path.join(src, f"{name}.json")
    if not os.path.exists(path):
        continue
    d = json.load(open(path))
    rows = d["rows"][1:]
    for label, want in (("listening", True), ("speaking", False)):
        prof = [r for r in rows if r["is_listen"] == want]
        eager = [r["wall_s"] for r in d.get("eager", [])[1:] if r["is_listen"] == want]
        comp = [r["wall_s"] for r in d.get("compiled", []) if r["pass"] == "compiled_second" and r["chunk"] > 0 and r["is_listen"] == want]
        busy = st.median(r["gpu_busy_s"] for r in prof)
        share = f"{busy / st.median(eager):.2f}" if eager else ""
        lines.append(f"| {d['gpu']} | {label} | {med(eager)} | {busy:.3f} | {st.median(r['kernels'] for r in prof):.0f} | {share} | {med(comp)} |")
d = json.load(open(os.path.join(src, "H100.json")))
lines += ["", "## Top ops in speaking chunks by CPU time, H100", "", "| op | calls | self_cpu_s | self_gpu_s |", "|---|---|---|---|"]
lines += [f"| {t['op']} | {t['calls']} | {t['self_cpu_s']} | {t['self_gpu_s']} |" for t in d["top_ops_speaking"][:12]]
open(os.path.join(out_dir, "profile.md"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines[:10]))
