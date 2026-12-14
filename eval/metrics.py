"""Score the lean run: per-chunk replay logs -> per-question tables.

Usage:
    python eval/metrics.py results/raw            # reads results/raw/{clips,runs}
    python eval/metrics.py results/raw --out results/tables

Inputs (written by modal/lean-run.py):
    ../../data/clips/manifest.json              utterance times, expected keywords, windows
    runs/<batch>/<run_id>/summary.json          job, env, playback timeline
    runs/<batch>/<run_id>/chunks.jsonl          one row per 1 s chunk
    runs/<batch>/<run_id>/asr.json (optional)   Whisper transcript of each model turn

Time conventions. Chunk k carries input seconds [k, k+1). Its output can only start
playing at k+1 (the chunk must be complete) plus compute time. "Replay" latency
ignores compute; "wall" latency adds the measured compute of the chunk that started
speaking plus a 0.2 s client playback buffer. Model audio queues: a chunk's audio
plays after audio already queued. All metric definitions are in docs/lean-run.md.

Pure standard library, so it runs anywhere.
"""

import argparse
import array
import csv
import glob
import json
import math
import os
import re
import statistics as st
import wave
from collections import Counter, defaultdict

def clips_dir(raw):
    """Input clips live in data/clips. raw is results/raw, so look two levels up."""
    d = os.path.join(raw, "clips")
    return d if os.path.isdir(d) else os.path.normpath(os.path.join(raw, "..", "..", "data", "clips"))


PLAYBACK_BUFFER_S = 0.2
MISSED_TURN_S = 3.0
CJK = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯]")


# ---------------------------------------------------------------- true end of speech
SPEECH_FLOOR_DB = -40.0  # a 20 ms frame counts as speech if within 40 dB of the clip's loudest frame


def speech_ends(root, clips):
    """The spec's utterance end times include the TTS voice's trailing silence, about
    0.4 to 0.7 s. Measure where speech really ends from the clean waveform (noisy
    copies use their clean source). Returns {clip_id: [end per utterance]}."""
    out, cache = {}, {}
    for cid, c in clips.items():
        src = c.get("noise_of") or cid
        if src not in cache:
            path = os.path.join(clips_dir(root), clips[src]["wav"])
            if not os.path.exists(path):
                continue
            w = wave.open(path)
            a = array.array("h", w.readframes(w.getnframes()))
            hop = w.getframerate() // 50
            rms = [math.sqrt(sum(x * x for x in a[i:i + hop]) / hop) for i in range(0, len(a) - hop, hop)]
            cache[src] = (rms, max(rms) * 10 ** (SPEECH_FLOOR_DB / 20))
        rms, thr = cache[src]
        ends = []
        for u in c["utterances"]:
            lo, hi = int(u["start"] * 50), min(int((u["end"] + 0.3) * 50), len(rms))
            active = [i for i in range(lo, hi) if rms[i] > thr]
            ends.append(round((active[-1] + 1) / 50, 3) if active else u["end"])
        out[cid] = ends
    return out


# ---------------------------------------------------------------- loading
def load(root):
    manifest_path = os.path.join(clips_dir(root), "manifest.json")
    clips = {c["id"]: c for c in json.load(open(manifest_path))["clips"]} if os.path.exists(manifest_path) else {}
    runs = []
    for sp in sorted(glob.glob(os.path.join(root, "runs", "*", "*", "summary.json"))):
        d = os.path.dirname(sp)
        s = json.load(open(sp))
        rows = [json.loads(line) for line in open(os.path.join(d, "chunks.jsonl"))]
        asr = json.load(open(os.path.join(d, "asr.json"))) if os.path.exists(os.path.join(d, "asr.json")) else None
        runs.append({"dir": d, "summary": s, "rows": rows, "asr": asr, "clip": clips.get(s["job"]["clip"])})
    errors = sorted(glob.glob(os.path.join(root, "runs", "*", "*", "error.txt")))
    ends = speech_ends(root, clips)
    for c in clips.values():
        for u, e in zip(c["utterances"], ends.get(c["id"], [])):
            u["spec_end"], u["end"] = u["end"], e  # latency is measured from the real end of speech
    return clips, runs, errors


def pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def r3(x):
    return None if x is None else round(x, 3)


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\-]", " ", (t or "").lower())).strip()


def hit(text, keywords, squash=True):
    """Whole-word match, plus a match with all spaces removed, because the model's
    text stream often splits tokens ("GATE 4 2", "SKY2 026", "1 20"). The squashed
    match is off for forbidden words, where it misfires ("pen" inside "open")."""
    t = norm(text)
    squashed = t.replace(" ", "")
    for k in keywords:
        k = norm(k)
        if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", t):
            return True
        if squash and len(k.replace(" ", "")) >= 3 and k.replace(" ", "") in squashed:
            return True
    return False


# ---------------------------------------------------------------- per-run analysis
def speak_onsets(rows):
    """Chunks where the model starts speaking (SPEAK after LISTEN, with audio)."""
    out, prev = [], True
    for r in rows:
        speaking = (not r["is_listen"]) and (r.get("audio_s", 0) > 0 or r["text"].strip())
        if speaking and prev:
            out.append(r["chunk"])
        prev = not speaking
    return out


def reply_text(rows, k, stop_t):
    """Concatenate model text from chunk k until it returns to LISTEN for 2+ chunks or stop_t."""
    parts, quiet = [], 0
    for r in rows[k:]:
        if r["chunk"] >= stop_t:
            break
        if r["is_listen"]:
            quiet += 1
            if quiet >= 2:
                break
        else:
            quiet = 0
            parts.append(r["text"])
    return "".join(parts).strip()


def playing(playback, t0, t1):
    """Seconds of model audio playing inside [t0, t1)."""
    return sum(max(0.0, min(e, t1) - max(s, t0)) for s, e, _ in playback)


def analyse_turns(run):
    rows, clip, pb = run["rows"], run["clip"], run["summary"]["playback"]
    if not clip:
        return []
    utts = clip["utterances"]
    out = []
    for i, u in enumerate(utts):
        nxt = utts[i + 1]["start"] if i + 1 < len(utts) else len(rows)
        # first chunk at/after the end of the utterance where the model is speaking
        k = next((r["chunk"] for r in rows if r["chunk"] + 1 > u["end"] and r["chunk"] < nxt
                  and not r["is_listen"] and (r.get("audio_s", 0) > 0 or r["text"].strip())), None)
        rec = {"run_id": run["summary"]["run_id"], "clip": clip["id"], "group": clip["group"], "tag": u["tag"],
               "utterance": u["text"], "t_end": u["end"], "t_end_spec": u.get("spec_end"), "first_speak_chunk": k}
        if k is None:
            rec.update(rl_replay=None, rl_wall=None, missed=True, missed_3s=True, answer="")
        else:
            rl_replay = (k + 1) - u["end"]
            rl_wall = rl_replay + rows[k]["total_s"] + PLAYBACK_BUFFER_S
            ans = reply_text(rows, k, nxt)
            rec.update(rl_replay=r3(rl_replay), rl_wall=r3(rl_wall), missed=False, missed_3s=rl_replay > MISSED_TURN_S, answer=ans)
        # talk-over: model audio playing while this utterance is being spoken
        rec["talk_over_s"] = r3(playing(pb, u["start"], u["end"]))
        # was model audio still playing as the user finished? then the "reply" may be the old answer continuing
        rec["model_busy_at_end"] = playing(pb, u["end"] - 0.3, u["end"]) > 0
        rec["no_answer"] = rec["missed"] or not rec["answer"].strip()
        if u.get("expect"):
            rec["correct"] = hit(rec["answer"], u["expect"])
        if u.get("expect_none"):
            rec["hallucinated"] = hit(rec["answer"], u["expect_none"], squash=False)
        rec["cjk"] = bool(CJK.search(rec["answer"]))
        # barge-in: model was talking when the user cut in; how fast does it go quiet?
        if u["tag"] == "barge_in":
            s = u["start"]
            was_playing = playing(pb, s - 0.5, s + 0.01) > 0
            first_listen = next((r["chunk"] for r in rows if r["chunk"] >= int(s) and r["is_listen"]), None)
            audio_after = max([e for st_, e, ci in pb if ci < (first_listen if first_listen is not None else 10**9)] + [s]) - s
            rec.update(model_talking_at_barge=was_playing, yielded=first_listen is not None,
                       barge_decision_s=r3(None if first_listen is None else (first_listen + 1) - s),
                       barge_audio_tail_s=r3(max(0.0, audio_after)))
        out.append(rec)
    return out


def analyse_windows(run):
    rows, clip = run["rows"], run["clip"]
    if not clip:
        return []
    onsets = speak_onsets(rows)
    out = []
    for w in clip.get("windows", []):
        if w["tag"] not in ("should_stay_quiet", "should_engage"):
            continue
        ons = [k for k in onsets if w["start"] <= k < w["end"]]
        spoke_s = sum(1 for r in rows if w["start"] <= r["chunk"] < w["end"] and not r["is_listen"])
        text = "".join(r["text"] for r in rows if w["start"] <= r["chunk"] < w["end"] and not r["is_listen"]).strip()
        minutes = (w["end"] - w["start"]) / 60
        out.append({"run_id": run["summary"]["run_id"], "clip": clip["id"], "prompt": run["summary"]["job"].get("prompt_key"),
                    "window": w["tag"], "seconds": round(w["end"] - w["start"], 1), "speak_onsets": len(ons),
                    "onsets_per_min": round(len(ons) / minutes, 2) if minutes else None, "speak_chunks": spoke_s,
                    "first_onset_s": (ons[0] - w["start"]) if ons else None, "text": text[:300]})
    return out


def speed_rows(run):
    s, rows = run["summary"], run["rows"]
    body = rows[1:] if len(rows) > 1 else rows  # chunk 0 includes warm-up
    tot = [r["total_s"] for r in body]
    lis = [r["total_s"] for r in body if r["is_listen"]]
    spk = [r["total_s"] for r in body if not r["is_listen"]]
    return {"run_id": s["run_id"], "batch": s["batch"], "gpu": s["env"]["gpu"], "compile": s["env"].get("compile", False),
            "chunks": len(rows), "first_chunk_s": r3(rows[0]["total_s"]) if rows else None,
            "p50_s": r3(pct(tot, 50)), "p95_s": r3(pct(tot, 95)), "max_s": r3(max(tot) if tot else None),
            "over_1s_pct": round(100 * sum(t > 1.0 for t in tot) / len(tot), 1) if tot else None,
            "listen_p50_s": r3(pct(lis, 50)), "speak_p50_s": r3(pct(spk, 50)), "speak_p95_s": r3(pct(spk, 95)),
            "load_s": s["env"].get("load_s"), "vram_peak_gb": s.get("vram_peak_gb")}


def long_rows(run):
    """Per-minute health of a long session."""
    rows = run["rows"]
    out = []
    for m in range(0, (len(rows) + 59) // 60):
        seg = rows[m * 60:(m + 1) * 60]
        text = "".join(r["text"] for r in seg if not r["is_listen"])
        words = norm(text).split()
        loops = sum(1 for i in range(len(words) - 8) if words[i:i + 4] == words[i + 4:i + 8])
        out.append({"run_id": run["summary"]["run_id"], "window": run["summary"].get("window_effective"), "minute": m + 1,
                    "speak_chunks": sum(not r["is_listen"] for r in seg), "cjk_chars": len(CJK.findall(text)),
                    "repeat_loops": loops, "p50_s": r3(pct([r["total_s"] for r in seg], 50)), "p95_s": r3(pct([r["total_s"] for r in seg], 95)),
                    "kv_len_end": seg[-1].get("kv_len") if seg else None})
    return out


def run_rows(run):
    """Per-run flags: unprompted speech at session start and any CJK anywhere."""
    rows = run["rows"]
    first_utt = min([u["start"] for u in (run["clip"] or {}).get("utterances", [])] + [len(rows)])
    start_text = "".join(r["text"] for r in rows if r["chunk"] < min(first_utt, 5) and not r["is_listen"])
    all_text = "".join(r["text"] for r in rows)
    return {"run_id": run["summary"]["run_id"], "group": (run["clip"] or {}).get("group"),
            "prompt": run["summary"]["job"].get("prompt_key"),
            "spoke_at_start": bool(start_text.strip()), "start_text": start_text.strip()[:80],
            "cjk_at_start": bool(CJK.search(start_text)), "cjk_anywhere": bool(CJK.search(all_text)),
            "cjk_chars": len(CJK.findall(all_text))}


def wer(ref, hyp):
    r, h = norm(ref).split(), norm(hyp).split()
    if not r:
        return None
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / len(r)


def cer_nospace(ref, hyp):
    """Character error rate with spaces removed. The model's text stream drops and
    inserts spaces between tokens ("lookslike"), which inflates word-level WER."""
    r, h = norm(ref).replace(" ", ""), norm(hyp).replace(" ", "")
    if not r:
        return None
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / len(r)


def speech_rows(run):
    if not run["asr"]:
        return []
    rows = {r["chunk"]: r for r in run["rows"]}
    out = []
    for t in run["asr"]:
        model_text = "".join(rows[i]["text"] for i in t["chunks"] if i in rows)
        out.append({"run_id": run["summary"]["run_id"], "start": t["start"], "model_text": model_text, "asr_text": t["asr_text"],
                    "wer": r3(wer(model_text, t["asr_text"])), "cer_nospace": r3(cer_nospace(model_text, t["asr_text"])), "cjk_text": bool(CJK.search(model_text)),
                    "cjk_asr": bool(CJK.search(t["asr_text"]))})
    return out


# ---------------------------------------------------------------- aggregation
def write_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def md_table(rows, cols):
    if not rows:
        return "_no data_\n"
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + " |")
    return "\n".join(lines) + "\n"


def rate(xs):
    xs = [x for x in xs if x is not None]
    return f"{sum(xs)}/{len(xs)}" if xs else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(a.root.rstrip("/")), "tables")
    os.makedirs(out, exist_ok=True)
    clips, runs, errors = load(a.root)

    behaviour = [r for r in runs if r["summary"]["batch"] == "suite-L40S"]
    enref = [r for r in runs if r["summary"]["batch"] == "suite-L40S-enref"]
    enref_flags = [run_rows(r) for r in enref]
    enref_turns = [t for r in enref for t in analyse_turns(r)]
    turns = [t for r in behaviour for t in analyse_turns(r)]
    windows = [w for r in behaviour for w in analyse_windows(r)]
    speed = [speed_rows(r) for r in runs if r["rows"]]
    longs = [x for r in behaviour if r["clip"] and r["clip"]["group"] == "long" for x in long_rows(r)]
    speech = [x for r in behaviour for x in speech_rows(r)]
    runflags = [run_rows(r) for r in behaviour]

    write_csv(os.path.join(out, "turns.csv"), turns)
    write_csv(os.path.join(out, "proactive.csv"), windows)
    write_csv(os.path.join(out, "speed.csv"), speed)
    write_csv(os.path.join(out, "long_session.csv"), longs)
    write_csv(os.path.join(out, "speech.csv"), speech)
    write_csv(os.path.join(out, "runs.csv"), runflags + enref_flags)

    # ---- headline numbers per group
    by_group = defaultdict(list)
    for t in turns:
        by_group[t["group"]].append(t)
    head = []
    for g, ts in sorted(by_group.items()):
        rl = [t["rl_replay"] for t in ts if t["rl_replay"] is not None]
        rw = [t["rl_wall"] for t in ts if t["rl_wall"] is not None]
        scored = [t["correct"] for t in ts if "correct" in t]
        rlc = [t["rl_replay"] for t in ts if t["rl_replay"] is not None and not t["model_busy_at_end"]]
        head.append({"group": g, "turns": len(ts), "rl_replay_p50": r3(pct(rl, 50)), "rl_replay_p90": r3(pct(rl, 90)),
                     "clean_turns": len(rlc), "rl_clean_p50": r3(pct(rlc, 50)), "rl_clean_p90": r3(pct(rlc, 90)),
                     "no_answer": rate([t["no_answer"] for t in ts]),
                     "rl_wall_p50_L40S": r3(pct(rw, 50)), "missed": rate([t["missed"] for t in ts]),
                     "missed_or_late_3s": rate([t["missed_3s"] for t in ts]),
                     "talked_over_user": rate([t["talk_over_s"] > 0.3 for t in ts]),
                     "correct": rate(scored), "cjk": rate([t["cjk"] for t in ts])})
    barge = [t for t in turns if t["tag"] == "barge_in"]
    snr = defaultdict(list)
    for t in turns:
        c = clips.get(t["clip"], {})
        snr[c.get("snr_db", "clean")].append(t)
    noise = []
    for k, ts in snr.items():
        if not any(clips.get(t["clip"], {}).get("noise_of") or clips.get(t["clip"], {}).get("group") == "q2" for t in ts):
            continue
        ts = [t for t in ts if clips.get(t["clip"], {}).get("group") in ("q2", "noise")]
        rl = [t["rl_replay"] for t in ts if t["rl_replay"] is not None]
        noise.append({"snr_db": k, "turns": len(ts), "rl_replay_p50": r3(pct(rl, 50)), "missed_or_late_3s": rate([t["missed_3s"] for t in ts]),
                      "no_answer": rate([t["no_answer"] for t in ts]),
                      "correct": rate([t["correct"] for t in ts if "correct" in t])})
    # pooled speed per batch: every chunk after the first, across all runs in the batch
    pooled = []
    for b in sorted({r["summary"]["batch"] for r in runs}):
        ch = [c for r in runs if r["summary"]["batch"] == b for c in r["rows"][1:]]
        lis = [c["total_s"] for c in ch if c["is_listen"]]
        spk = [c["total_s"] for c in ch if not c["is_listen"]]
        tot = lis + spk
        if not tot:
            continue
        pooled.append({"batch": b, "runs": sum(r["summary"]["batch"] == b for r in runs), "chunks": len(tot),
                       "listen_p50_s": r3(pct(lis, 50)), "speak_p50_s": r3(pct(spk, 50)), "speak_p95_s": r3(pct(spk, 95)),
                       "over_1s": f"{sum(t > 1.0 for t in tot)}/{len(tot)}"})
    wers = [s["wer"] for s in speech if s["wer"] is not None]
    en = [s for s in speech if not s["cjk_text"] and not s["cjk_asr"] and s["cer_nospace"] is not None]
    cers = [s["cer_nospace"] for s in en]

    md = ["# Lean run: summary tables", "",
          f"Runs scored: {len(runs)} ({len(behaviour)} behaviour). Runs that crashed: {len(errors)}.", "",
          "## Turn-taking, accuracy and leakage by clip group", "",
          "Clean turns are the ones where no model audio was playing as the user finished, so the reply can't be an old answer still running. "
          "No answer means the model never spoke, or spoke with no text at all.", "",
          md_table(head, ["group", "turns", "rl_replay_p50", "rl_replay_p90", "clean_turns", "rl_clean_p50", "rl_clean_p90", "rl_wall_p50_L40S", "missed", "no_answer", "missed_or_late_3s", "talked_over_user", "correct", "cjk"]),
          "## Session start and language leakage", "",
          f"Runs that spoke before the user said anything: {rate([r['spoke_at_start'] for r in runflags])}. "
          f"Of those in Chinese: {rate([r['cjk_at_start'] for r in runflags if r['spoke_at_start']])}. "
          f"Runs with any CJK text: {rate([r['cjk_anywhere'] for r in runflags])}.", "",
          md_table([r for r in runflags if r["spoke_at_start"]], ["run_id", "prompt", "cjk_at_start", "start_text"]),
          "## English reference voice rerun", "",
          f"Runs: {len(enref)}. Spoke before the user: {rate([r['spoke_at_start'] for r in enref_flags])}. "
          f"Of those in Chinese: {rate([r['cjk_at_start'] for r in enref_flags if r['spoke_at_start']])}. "
          f"Any CJK: {rate([r['cjk_anywhere'] for r in enref_flags])}. "
          f"Turns correct: {rate([t['correct'] for t in enref_turns if 'correct' in t])}.", "",
          md_table(enref_flags, ["run_id", "prompt", "spoke_at_start", "cjk_at_start", "start_text"]),
          "## Barge-in", "",
          md_table(barge, ["run_id", "model_talking_at_barge", "yielded", "barge_decision_s", "barge_audio_tail_s", "correct", "answer"]),
          "## Vision probes", "",
          md_table([t for t in turns if t["group"] == "vision"], ["run_id", "tag", "rl_replay", "correct", "hallucinated", "answer"]),
          "## Proactive behaviour", "",
          md_table(windows, ["run_id", "prompt", "window", "seconds", "speak_onsets", "onsets_per_min", "first_onset_s", "text"]),
          "## Noise robustness (Q2 clips)", "",
          md_table(noise, ["snr_db", "turns", "rl_replay_p50", "missed_or_late_3s", "no_answer", "correct"]),
          "## Long session, per minute", "",
          md_table(longs, ["run_id", "window", "minute", "speak_chunks", "cjk_chars", "repeat_loops", "p50_s", "p95_s", "kv_len_end"]),
          "## Speed per 1 s chunk (Q1)", "",
          md_table(speed, ["run_id", "gpu", "compile", "chunks", "first_chunk_s", "p50_s", "p95_s", "max_s", "over_1s_pct", "listen_p50_s", "speak_p50_s", "vram_peak_gb"]),
          "## Speed pooled per batch", "",
          "Every chunk after the first in every run of the batch. The report quotes these.", "",
          md_table(pooled, ["batch", "runs", "chunks", "listen_p50_s", "speak_p50_s", "speak_p95_s", "over_1s"]),
          "## Speech (Whisper vs the model's own text)", "",
          f"Turns transcribed: {len(speech)}. Median WER: {r3(pct(wers, 50))}. Mean WER: {r3(st.mean(wers)) if wers else None}. "
          f"Turns with CJK in text: {sum(s['cjk_text'] for s in speech)}. In audio transcript: {sum(s['cjk_asr'] for s in speech)}. "
          f"English-only turns: {len(en)}, character error rate without spaces median {r3(pct(cers, 50))}, p90 {r3(pct(cers, 90))}, "
          f"turns at or under 5 percent: {sum(c <= 0.05 for c in cers)}. "
          f"Turns with audio but no model text: {sum(1 for s in speech if not s['model_text'].strip())}, by run: "
          f"{dict(Counter(s['run_id'] for s in speech if not s['model_text'].strip()))}. "
          f"English-text turns where Whisper heard CJK in the audio: {sum(1 for s in speech if s['cjk_asr'] and not s['cjk_text'] and s['model_text'].strip())}.", "",
          "## Long session answers", "",
          "Questions after the opening fact, and how many got any text back.", "",
          md_table([{"run_id": rid, "questions": len(ts), "answered": sum(1 for t in ts if t["answer"].strip()),
                     "recall_answer": next((t["answer"] for t in ts if t["tag"] == "recall"), "")}
                    for rid, ts in sorted(defaultdict(list, {r: [t for t in turns if t["run_id"] == r and t["tag"] != "fact"]
                                                              for r in {t["run_id"] for t in turns if t["group"] == "long"}}).items())],
                   ["run_id", "questions", "answered", "recall_answer"]), ""]
    if errors:
        md += ["## Crashed runs", "",
               "All three are the same job: the official sample `assets/omni_duplex2.mp4` failed in ffmpeg when its audio "
               "track was extracted, before the model saw anything. Paid steps are never retried, so speed on each GPU "
               "comes from the other four clips.", ""] + [f"- {os.path.relpath(e, a.root)}" for e in errors] + [""]
    with open(os.path.join(out, "summary.md"), "w") as f:
        f.write("\n".join(md))
    print(f"Wrote tables to {out}/ ({len(turns)} turns, {len(speed)} speed rows, {len(speech)} speech turns)")


if __name__ == "__main__":
    main()
