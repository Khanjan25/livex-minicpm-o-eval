"""Compare the cascaded baseline with MiniCPM-o on the same clips, and summarise
the concurrency sweep.

Usage:
    python eval/compare.py results/raw results/tables

Writes results/tables/compare.md and compare.csv. MiniCPM-o wall latency on an A100
is its replay latency on each turn plus the pooled A100 median compute of a speaking
chunk plus the same 0.2 s playback buffer, as in the main report.
"""

import csv
import importlib.util
import re
import json
import os
import statistics as st
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("metrics", os.path.join(HERE, "metrics.py"))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

GROUP_NAME = {"q2": "everyday questions", "vision": "vision", "faq": "facts in the prompt", "barge": "interruption clips", "noise": "crowd noise"}


def p(xs, q):
    xs = [x for x in xs if x is not None]
    return None if not xs else round(M.pct(xs, q), 2)


def cascade_rows(raw, name="all.json"):
    """The cascade run measured from the spec's end times, which include the TTS
    voice's trailing silence. Shift endpoint and wall to the real end of speech,
    measured the same way as for MiniCPM-o."""
    path = os.path.join(raw, "runs", "cascade-A100", name)
    if not os.path.exists(path):
        return None, []
    d = json.load(open(path))
    clips = {c["id"]: c for c in json.load(open(os.path.join(M.clips_dir(raw), "manifest.json")))["clips"]}
    ends = M.speech_ends(raw, clips)
    rows = []
    for cid, c in d["clips"].items():
        for i, t in enumerate(c["turns"]):
            r = {"clip": cid, "group": c["group"], "tag": t["tag"], "missed": t.get("missed", False)}
            if not r["missed"]:
                shift = t["end"] - ends[cid][i]
                t = dict(t, endpoint_s=round(t["endpoint_s"] + shift, 3), wall_s=round(t["wall_s"] + shift, 3))
                r.update({k: t[k] for k in ("endpoint_s", "asr_s", "llm_ttft_s", "llm_first_sentence_s", "tts_first_s", "wall_s", "answer", "asr_text")})
                r["refused"] = bool(re.search(r"can't tell|not my area|i can't help|i cannot", t["answer"], re.I))
                if t.get("expect"):
                    r["correct"] = M.hit(t["answer"], t["expect"])
                r["asr_wer"] = M.wer(t["utterance"], t["asr_text"])
            r["vad_start_delay_s"] = t.get("vad_start_delay_s")
            r["early_endpoints"] = t.get("early_endpoints", 0)
            rows.append(r)
    return d["env"], rows


def minicpm_rows(tables):
    turns = list(csv.DictReader(open(os.path.join(tables, "turns.csv"))))
    return turns


def a100_speak_p50(raw):
    ch = []
    d = os.path.join(raw, "runs", "speed-A100")
    for run in os.listdir(d):
        f = os.path.join(d, run, "chunks.jsonl")
        if os.path.exists(f):
            ch += [r["total_s"] for r in [json.loads(x) for x in open(f)][1:] if not r["is_listen"]]
    return M.pct(ch, 50)


def matched_turns(raw):
    """MiniCPM-o on the cascade's terms: same clips, one run each, the cascade's prompts,
    the English reference voice, greedy decoding, chunks fed in real time on an A100.
    Reply time is measured on the clock: when the first reply chunk's audio would start
    playing, after its compute, the 0.2 s buffer and any audio already queued."""
    root = os.path.join(raw, "matched")
    if not os.path.isdir(root):
        return None, []
    clips, _, _ = M.load(raw)
    out, env = [], None
    for cid in sorted(os.listdir(root)):
        d = os.path.join(root, cid)
        if not os.path.exists(os.path.join(d, "summary.json")):
            continue
        s = json.load(open(os.path.join(d, "summary.json")))
        env = dict(s["env"], decode_mode=s["job"]["decode_mode"])
        rows = [json.loads(x) for x in open(os.path.join(d, "chunks.jsonl"))]
        run = {"summary": s, "rows": rows, "clip": clips[cid]}
        for t in M.analyse_turns(run):
            k = t["first_speak_chunk"]
            # first audio from chunk k onward; a reply chunk can carry text before its audio
            st = next((st for st, _, ci in s["playback"] if k is not None and ci >= k), None)
            t["e2e_s"] = None if st is None or t["no_answer"] else round(st - t["t_end"], 3)
            t["refused"] = bool(re.search(r"can't tell|not my area|i can't help|i cannot", t["answer"], re.I))
            t["max_late_s"] = max(r["late_s"] for r in rows)
            out.append(t)
    return env, out


def concurrency(raw):
    """Rows come from RESULT_JSON lines in the Modal run log (rows.jsonl): the return
    value couldn't be fetched through the network proxy, the log lines could."""
    out = []
    path = os.path.join(raw, "runs", "concurrency", "rows.jsonl")
    if not os.path.exists(path):
        return out
    for line in open(path):
        d = json.loads(line)
        sess = d["sessions"]
        rows = [r for s in sess for r in s["rows"][1:]]
        spk = [r["compute_s"] for r in rows if not r["is_listen"]]
        lis = [r["compute_s"] for r in rows if r["is_listen"]]
        late = [r["late_s"] for r in rows]
        out.append({"gpu": d["gpu"], "sessions": d["n"], "chunks": len(rows),
                    "listen_p50_s": p(lis, 50), "speak_p50_s": p(spk, 50), "speak_p95_s": p(spk, 95),
                    "over_1s": f"{sum(r['compute_s'] > 1.0 for r in rows)}/{len(rows)}",
                    "late_p95_s": p(late, 95), "late_max_s": round(max(late), 2) if late else None,
                    "keeps_up": (max(late) < 1.0) if late else None,
                    "vram_per_session_gb": max(s["vram_gb"] for s in sess)})
    return sorted(out, key=lambda r: (r["gpu"], r["sessions"]))


def main():
    raw, tables = sys.argv[1:3]
    env, crows = cascade_rows(raw)
    mturns = [t for t in minicpm_rows(tables) if t["run_id"].endswith("__s0") or t["run_id"].endswith("__s1")]
    spk = a100_speak_p50(raw)
    md = ["# Cascaded baseline vs MiniCPM-o, and concurrency", ""]
    if env:
        md += [f"Cascade: {env['llm']}, {env['asr']}, {env['tts']}, {env['vad']} with {env['vad_silence_ms']} ms of silence to end a turn, on {env['gpu']}. One run per clip, greedy decoding.", "",
               f"MiniCPM-o wall latency on A100 = replay latency + {spk:.3f} s (pooled A100 median speaking chunk) + 0.2 s buffer. Two seeds per clip, from the L40S suite.", ""]
        by = defaultdict(lambda: {"c": [], "m": []})
        for r in crows:
            by[r["group"]]["c"].append(r)
        for t in mturns:
            if t["group"] in GROUP_NAME:
                by[t["group"]]["m"].append(t)
        table = []
        for g in ["q2", "vision", "faq", "barge", "noise"]:
            c, m = by[g]["c"], by[g]["m"]
            if not c:
                continue
            m_wall = [float(t["rl_replay"]) + spk + M.PLAYBACK_BUFFER_S for t in m if t["rl_replay"]]
            table.append({
                "clips": GROUP_NAME[g],
                "cascade_turns": len(c),
                "cascade_wall_p50_s": p([r.get("wall_s") for r in c], 50),
                "cascade_wall_p90_s": p([r.get("wall_s") for r in c], 90),
                "minicpm_wall_p50_s": p(m_wall, 50),
                "minicpm_wall_p90_s": p(m_wall, 90),
                "cascade_missed": M.rate([r["missed"] for r in c]),
                "minicpm_missed": M.rate([t["missed"] == "True" for t in m]),
                "cascade_correct": M.rate([r["correct"] for r in c if "correct" in r]),
                "minicpm_correct": M.rate([t["correct"] == "True" for t in m if t.get("correct") not in ("", None)]),
            })
        md += [M.md_table(table, list(table[0].keys())) if table else "_no data_\n", ""]
        ok = [r for r in crows if not r["missed"]]
        md += ["## Where the cascade's time goes (all answered turns)", "",
               M.md_table([{"stage": k, "p50_s": p([r[k] for r in ok], 50), "p90_s": p([r[k] for r in ok], 90)}
                           for k in ("endpoint_s", "asr_s", "llm_ttft_s", "llm_first_sentence_s", "tts_first_s", "wall_s")], ["stage", "p50_s", "p90_s"]), ""]
        _, n90 = cascade_rows(raw, "noise_vad90.json")
        if n90:
            md += [f"Crowd noise with the voice detector's threshold raised from 0.5 to 0.9: {sum(not r['missed'] for r in n90)} of {len(n90)} questions answered.", ""]
        md += [f"Cascade replies that refused a fair request: {sum(r.get('refused', False) for r in crows)} of {sum(not r['missed'] for r in crows)} answered turns: "
               + "; ".join(f"{r['clip']} ({r['answer'][:40]})" for r in crows if r.get("refused")) + ".", ""]
        barge = [r for r in crows if r["tag"] == "barge_in"]
        md += [f"Interruptions: the voice detector flagged the user's interruption a median of {p([r['vad_start_delay_s'] for r in barge], 50)} s after they started talking "
               f"({len(barge)} interruptions). A cascade stops on that event, so its barge-in time is that plus flushing the audio queue.", "",
               f"Turns where the voice detector ended the turn mid-sentence at least once: {sum(r['early_endpoints'] > 0 for r in crows)}/{len(crows)}.", "",
               "## Cascade, every turn", "",
               M.md_table(crows, ["clip", "tag", "wall_s", "endpoint_s", "asr_s", "llm_first_sentence_s", "tts_first_s", "correct", "asr_text", "answer"]), ""]
        with open(os.path.join(tables, "compare.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in crows for k in r)))
            w.writeheader()
            w.writerows(crows)
    menv, mt = matched_turns(raw)
    if mt:
        md += ["## MiniCPM-o on the cascade's terms, timed end to end", "",
               f"Same clips as the cascade, one run each, the cascade's prompts, the English reference voice, {menv['decode_mode']} decoding, "
               f"on {menv['gpu']}. Chunks were fed in real time and reply time is read off the clock: from the true end of speech to when the "
               "first reply audio starts playing, after compute, the 0.2 s buffer and any audio already queued. "
               f"No chunk finished more than {max(t['max_late_s'] for t in mt):.2f} s after it arrived.", ""]
        tab = []
        for g in ["q2", "vision", "faq", "barge", "noise"]:
            m = [t for t in mt if t["group"] == g]
            c = [r for r in crows if r["group"] == g]
            e2e = [t["e2e_s"] for t in m if t["e2e_s"] is not None]
            clean = [t["e2e_s"] for t in m if t["e2e_s"] is not None and not t["model_busy_at_end"]]
            tab.append({"clips": GROUP_NAME[g], "turns": len(m),
                        "minicpm_e2e_p50_s": p(e2e, 50), "minicpm_e2e_p90_s": p(e2e, 90), "minicpm_e2e_p50_clean_s": p(clean, 50),
                        "cascade_wall_p50_s": p([r.get("wall_s") for r in c], 50),
                        "minicpm_no_answer": M.rate([t["no_answer"] for t in m]),
                        "minicpm_correct": M.rate([t["correct"] for t in m if "correct" in t]),
                        "cascade_correct": M.rate([r["correct"] for r in c if "correct" in r]),
                        "minicpm_cjk": M.rate([t["cjk"] for t in m])})
        md += [M.md_table(tab, list(tab[0].keys())), ""]
        allc = [t["e2e_s"] for t in mt if t["e2e_s"] is not None and t["group"] != "noise"]
        md += [f"All clean-audio turns: MiniCPM-o end-to-end median {p(allc, 50)} s, p90 {p(allc, 90)} s over {len(allc)} answered turns. "
               f"Refusals: {sum(t['refused'] for t in mt)} of {sum(not t['no_answer'] for t in mt)} answered turns. "
               f"Talk-over: {sum((t['talk_over_s'] or 0) > 0 for t in mt if t['group'] != 'noise')} of {sum(t['group'] != 'noise' for t in mt)} clean turns.", "",
               "## MiniCPM-o matched run, every turn", "",
               M.md_table(mt, ["clip", "tag", "e2e_s", "model_busy_at_end", "no_answer", "correct", "answer"]), ""]
        with open(os.path.join(tables, "matched.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in mt for k in r)))
            w.writeheader()
            w.writerows(mt)
    _, dn = cascade_rows(raw, "noise_vad50_denoised.json")
    if dn:
        md += [f"Crowd noise with SepFormer noise suppression in front of the voice detector, in 1 s blocks: {sum(not r['missed'] for r in dn)} of {len(dn)} questions answered.", ""]
    cc = os.path.join(raw, "runs", "cascade-A100", "concurrency.json")
    if os.path.exists(cc):
        d = json.load(open(cc))
        clips = {c["id"]: c for c in json.load(open(os.path.join(M.clips_dir(raw), "manifest.json")))["clips"]}
        ends = M.speech_ends(raw, clips)[d["env"]["clip"]]
        tab = []
        for n, rows in d["concurrency"].items():
            w = [r["wall_spec_s"] + r["spec_end"] - ends[r["turn"]] for r in rows]
            tab.append({"sessions": n, "turns": len(rows), "wall_p50_s": p(w, 50), "wall_p90_s": p(w, 90), "wall_max_s": round(max(w), 2)})
        md += ["## Cascade: several conversations on one A100", "",
               f"N sessions in one process share one copy of each model, unbatched, each replaying {d['env']['clip']} on the clock, "
               "starts spread evenly over one 11 s turn gap. Reply time from the true end of speech.", "",
               M.md_table(tab, ["sessions", "turns", "wall_p50_s", "wall_p90_s", "wall_max_s"]), ""]
    conc = concurrency(raw)
    md += ["## Concurrency: several MiniCPM-o sessions on one GPU", "",
           "Each session is its own process with its own model copy, fed a 45 s clip at real-time pace, starts staggered by 1/N s. "
           "Late is how long after a chunk arrived its compute finished. A session keeps up if no chunk finishes a full second late.", "",
           M.md_table(conc, ["gpu", "sessions", "chunks", "listen_p50_s", "speak_p50_s", "speak_p95_s", "over_1s", "late_p95_s", "late_max_s", "keeps_up", "vram_per_session_gb"]), "",
           "The A100 in this run was about 2.5 times slower than every other A100 run, even with one session: listening chunks took 0.50 s against 0.21 s. "
           "An earlier run of the same sweep lost its per-chunk rows in transfer but logged one summary line per step (first-run-summary.log, "
           "all chunks pooled). Its container ta-...GJ6C is the A100 and ta-...NPRT the H100, matched by which result was written first.", "",
           "| gpu | sessions | compute_p50_s | compute_p95_s | late_max_s |", "|---|---|---|---|---|",
           "| A100-80GB | 1 | 0.654 | 0.792 | 0.87 |", "| A100-80GB | 2 | 0.854 | 1.224 | 2.02 |", "| A100-80GB | 3 | 0.875 | 1.894 | 12.09 |",
           "| H100 | 1 | 0.858 | 1.006 | 1.40 |", "| H100 | 2 | 0.922 | 1.134 | 1.45 |", "| H100 | 3 | 0.984 | 1.372 | 3.31 |", ""]
    with open(os.path.join(tables, "compare.md"), "w") as f:
        f.write("\n".join(md))
    print("\n".join(md)[:3000])


if __name__ == "__main__":
    main()
