"""Build listenable demos: the clip's video, the user on the left channel and the reply on
the right, one video for MiniCPM-o and one for the cascade per clip, on one timeline, so overlap and interruptions can be heard.

    python eval/demos.py results/raw results/demos

Matched runs already place the model's audio on the real clock. For main runs the saved
track uses replay time, so each chunk's audio is moved to when it would really be ready on
the GPU it ran on: end of its chunk, plus that chunk's measured compute, plus the 0.2 s
buffer, after any audio still queued. Needs ffmpeg and numpy.
"""
import json
import os
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics as M  # noqa: E402

SR = 24000
DEMOS = [
    ("1-interruption", "matched", "barge_1", "The user cuts in at about 12 s with \"Sorry, stop. What's two plus two?\" and the model keeps telling the dragon story."),
    ("2-talk-over", "matched", "q2_turns_2", "Everyday questions on the cascade's prompt. The Everest answer is still playing when \"And which ocean is the largest?\" comes, so that question gets the rest of the old answer."),
    ("3-crowd-noise-0db", "matched", "q2_turns_1_snr0", "Crowd as loud as the user. The model still answers most questions, where the cascade never ended a turn."),
    ("4-card-swap", "matched", "v_swap", "The card changes from STOP to EXIT mid-clip and the model reads the new one after the follow-up question."),
    ("5-empty-hand", "matched", "v_empty_hand", "With the cascade's prompt the model says the person holds a pebble. The hand is empty."),
    ("6-real-interruption", "matched", "barge_2", "Both systems give a long answer and the user cuts in at 0:12. The cascade stops within half a second, MiniCPM-o after about 3.5 s."),
    ("7-chinese-opener", "runs/suite-L40S", "v_cats__default__off__s0", "Default reference voice. The model starts talking in Chinese as the user starts asking, then answers the cats question in English."),
]


def read_wav(path):
    with wave.open(path) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), np.int16).astype(np.float32) / 32768
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    return x, sr


def resample(x, sr):
    if sr == SR:
        return x
    t = np.arange(int(len(x) * SR / sr)) / SR
    return np.interp(t, np.arange(len(x)) / sr, x).astype(np.float32)


def model_track(run_dir, summary):
    x, sr = read_wav(os.path.join(run_dir, "model_audio.wav"))
    x = resample(x, sr)
    if summary.get("clock_playback"):
        return x
    rows = {r["chunk"]: r for r in (json.loads(l) for l in open(os.path.join(run_dir, "chunks.jsonl")))}
    out, cursor = np.zeros(len(x) + SR * 10, np.float32), 0.0
    for s, e, ci in summary["playback"]:
        seg = x[int(s * SR):int(e * SR)]
        start = max(ci + 1 + rows[ci]["total_s"] + 0.2, cursor)
        k = int(start * SR)
        out[k:k + len(seg)] = seg[:len(out) - k]
        cursor = start + len(seg) / SR
    return out


def cascade_track(raw, cid, n):
    """The cascade's replies on the same timeline. Each answer starts when the cascade's
    first audio was ready in the timed A100 run, and stops when its voice detector hears
    the user start the next turn, as a cascade cuts playback on barge-in."""
    d = json.load(open(os.path.join(raw, "runs", "cascade-A100", "all.json")))["clips"][cid]["turns"]
    out = np.zeros(n + SR * 20, np.float32)
    for i, t in enumerate(d):
        f = os.path.join(raw, "runs", "cascade-A100", "voiced", f"{cid}__{i}.wav")
        if t.get("missed") or not os.path.exists(f):
            continue
        x, sr = read_wav(f)
        x = resample(x, sr)
        start = t["end"] + t["wall_s"]
        stop = None
        for nt in d[i + 1:]:
            if nt.get("vad_start_delay_s") is not None and nt["start"] + nt["vad_start_delay_s"] > start:
                stop = nt["start"] + nt["vad_start_delay_s"]
                break
        if stop is not None:
            x = x[:max(0, int((stop - start) * SR))]
        k = int(start * SR)
        out[k:k + len(x)] = x[:len(out) - k]
    return out


def write_demo(out_dir, name, mp4_in, user, model):
    n = max(len(user), len(np.trim_zeros(model, "b")))
    st = np.zeros((n, 2), np.float32)
    st[:len(user), 0] = user[:n]
    m = model[:n]
    st[:len(m), 1] = m
    st /= max(1e-6, np.abs(st).max()) / 0.9
    tmp = os.path.join(out_dir, name + ".wav")
    with wave.open(tmp, "w") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    mp4 = os.path.join(out_dir, name + ".mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4_in, "-i", tmp,
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-tune", "stillimage",
                    "-c:a", "aac", "-b:a", "96k", mp4], check=True)
    os.remove(tmp)
    print(name, round(n / SR, 1), "s", os.path.getsize(mp4) // 1024, "KB")


def main():
    raw, out_dir = sys.argv[1:3]
    os.makedirs(out_dir, exist_ok=True)
    clips = {c["id"]: c for c in json.load(open(os.path.join(M.clips_dir(raw), "manifest.json")))["clips"]}
    for name, where, run, _ in DEMOS:
        d = os.path.join(raw, where, run)
        s = json.load(open(os.path.join(d, "summary.json")))
        clip = clips[s["job"]["clip"]]
        user, usr = read_wav(os.path.join(M.clips_dir(raw), clip["wav"]))
        user = resample(user, usr)
        model = model_track(d, s)
        mp4_in = os.path.join(M.clips_dir(raw), clip["mp4"])
        write_demo(out_dir, name + "-minicpm", mp4_in, user, model)
        write_demo(out_dir, name + "-cascade", mp4_in, user, cascade_track(raw, clip["id"], len(user)))


if __name__ == "__main__":
    main()
