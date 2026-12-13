"""MiniCPM-o 4.5 on the cascade's terms, timed end to end on an A100.

Same clips as the cascade baseline, one run each, the cascade's English prompts,
the English reference voice, and greedy decoding where the duplex API allows it.
Chunks are fed in real time, one per second, so a slow chunk delays the next one
exactly as it would live. Each chunk logs when its audio was ready, measured on
the clock, so reply time needs no estimate.

    modal run modal/matched-a100.py
    modal volume get livex-matched / results/raw/matched

Output per clip: results/raw/matched/<clip>/{summary.json,chunks.jsonl,model_audio.wav},
the same layout as the main runs, plus ready_s per chunk.
"""

import json
import os
import sys
import time

import modal

MODEL_ID = "openbmb/MiniCPM-o-4_5"
MODEL_REVISION = "fb09628e98b1f55d8d5b863e0eccfcdd11bff499"
MODEL_DIR = "/model"
OUT = "/out"

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS_LOCAL = os.path.join(HERE, "..", "results", "raw", "clips")
REF_LOCAL = os.path.join(HERE, "..", "data", "ref_en_dlc_1.wav")
sys.path.insert(0, HERE)

CLIPS = [
    "q2_turns_1", "q2_turns_2", "q2_turns_3", "q2_turns_4",
    "v_text", "v_digits", "v_count", "v_shape", "v_color", "v_cats", "v_empty_hand", "v_swap",
    "faq_1", "barge_1", "barge_2", "barge_3",
    "q2_turns_1_snr10", "q2_turns_1_snr0", "q2_turns_2_snr10", "q2_turns_2_snr0", "q2_turns_4_snr10", "q2_turns_4_snr0",
]
# the cascade's prompts, word for word
PROMPTS = {
    "default": "You are a helpful assistant on a live video call. You can see the user through their camera. Answer briefly in spoken English.",
    "kiosk": "You are a friendly airport help-desk assistant on a video kiosk. Greet people who approach or wave, answer briefly in English, and stay quiet when nobody needs you.",
    "faq": "You are the help-desk assistant for Skyline Airport. Answer briefly in English. Facts: The lounge is on level 3 and opens at 5 am. The Wi-Fi password is SKY2026. Lost and found is next to gate 12.",
}

# same image as modal/concurrency.py, so the build is cached
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "libsndfile1", "git")
    .pip_install("setuptools<81", "wheel")
    .pip_install("torch==2.8.0", "torchaudio==2.8.0", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install("transformers==4.51.0", "accelerate==1.12.0", "minicpmo-utils[all]==1.0.6",
                 "huggingface_hub[hf_transfer]>=0.30,<1.0", "soundfile")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "TOKENIZERS_PARALLELISM": "false"})
    .run_commands(f"python -c \"from huggingface_hub import snapshot_download as s; "
                  f"s(repo_id='{MODEL_ID}', revision='{MODEL_REVISION}', local_dir='{MODEL_DIR}')\"")
    .add_local_dir(CLIPS_LOCAL, "/clips")
    .add_local_file(REF_LOCAL, "/ref_en.wav")
)
app = modal.App("livex-minicpm-o-matched")
vol = modal.Volume.from_name("livex-matched", create_if_missing=True)


@app.function(image=image, gpu="A100-80GB", timeout=40 * 60, cpu=8, memory=64 * 1024, volumes={OUT: vol})
def matched(clip_ids: list = None) -> dict:
    import math
    import subprocess
    import tempfile

    import librosa
    import numpy as np
    import soundfile as sf
    import torch
    from PIL import Image
    from transformers import AutoModel

    SR = 16000
    manifest = {c["id"]: c for c in json.load(open("/clips/manifest.json"))["clips"]}
    model = AutoModel.from_pretrained(MODEL_DIR, trust_remote_code=True, attn_implementation="sdpa",
                                      torch_dtype=torch.bfloat16, init_vision=True, init_audio=True, init_tts=True)
    model.eval().cuda()
    model.init_tts()
    duplex = model.as_duplex()
    ref, _ = librosa.load("/ref_en.wav", sr=SR, mono=True)
    gpu = torch.cuda.get_device_name(0)

    def load(meta):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/clips/" + meta["mp4"], "-vf", "fps=1",
                            td + "/f_%06d.jpg"], check=True)
            frames = [Image.open(os.path.join(td, f)).convert("RGB") for f in sorted(os.listdir(td))]
        wav, _ = sf.read("/clips/" + meta["wav"], dtype="float32")
        k = math.ceil(len(wav) / SR)
        wav = np.pad(wav, (0, k * SR - len(wav)))
        return [wav[i * SR:(i + 1) * SR] for i in range(k)], (frames + [frames[-1]] * k)[:k]

    # pick greedy decoding if this build supports it, else fixed-seed sampling
    audio, frames = load(manifest["v_text"])
    decode = "greedy"
    duplex.prepare(prefix_system_prompt=PROMPTS["default"], ref_audio=ref, prompt_wav_path="/ref_en.wav")
    duplex.streaming_prefill(audio_waveform=audio[0], frame_list=[frames[0]], max_slice_nums=1, batch_vision_feed=False)
    try:
        duplex.streaming_generate(prompt_wav_path="/ref_en.wav", max_new_speak_tokens_per_chunk=20, decode_mode=decode)
    except Exception as e:  # noqa: BLE001
        print("greedy not supported:", repr(e)[:200])
        decode = "sampling"
    print("decode_mode", decode)

    done = {}
    for cid in clip_ids or CLIPS:
        meta = manifest[cid]
        audio, frames = load(meta)
        torch.manual_seed(0)
        duplex.prepare(prefix_system_prompt=PROMPTS[meta.get("prompt", "default")], ref_audio=ref, prompt_wav_path="/ref_en.wav")
        torch.cuda.synchronize()
        rows, out_audio = [], []
        t_go = time.perf_counter()
        for i in range(len(audio)):
            arrive = t_go + i + 1.0  # chunk i is complete at the end of its second
            while time.perf_counter() < arrive:
                time.sleep(0.001)
            a = time.perf_counter()
            duplex.streaming_prefill(audio_waveform=audio[i], frame_list=[frames[i]], max_slice_nums=1, batch_vision_feed=False)
            res = duplex.streaming_generate(prompt_wav_path="/ref_en.wav", max_new_speak_tokens_per_chunk=20, decode_mode=decode)
            torch.cuda.synchronize()
            c = time.perf_counter()
            w = res.get("audio_waveform")
            w = np.zeros(0, np.float32) if (w is None or res.get("is_listen")) else np.asarray(w, dtype=np.float32).reshape(-1)
            out_audio.append(w)
            rows.append({"chunk": i, "total_s": round(c - a, 4), "ready_s": round(c - t_go, 4),
                         "late_s": round(c - arrive, 4), "is_listen": bool(res.get("is_listen")),
                         "text": res.get("text") or "", "audio_s": round(len(w) / 24000, 3)})
        # playback on the real clock: audio starts once ready plus the 0.2 s buffer, after anything queued
        playback, cursor = [], 0.0
        for r, w in zip(rows, out_audio):
            if len(w):
                start = max(r["ready_s"] + 0.2, cursor)
                cursor = start + len(w) / 24000
                playback.append([round(start, 3), round(cursor, 3), r["chunk"]])
        track = np.zeros(int((max([p[1] for p in playback], default=len(audio)) + 1) * 24000), np.float32)
        for s, e, i in playback:
            w = out_audio[i]
            k = int(s * 24000)
            track[k:k + len(w)] = w[: len(track) - k]
        d = os.path.join(OUT, cid)
        os.makedirs(d, exist_ok=True)
        sf.write(os.path.join(d, "model_audio.wav"), track, 24000, subtype="PCM_16")
        with open(os.path.join(d, "chunks.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        summary = {"run_id": cid, "job": {"clip": cid, "prompt": PROMPTS[meta.get("prompt", "default")], "seed": 0,
                   "ref_audio": "ref_en_dlc_1.wav", "decode_mode": decode, "paced": True},
                   "env": {"gpu": gpu, "torch": torch.__version__, "model_revision": MODEL_REVISION},
                   "playback": playback, "clock_playback": True}
        json.dump(summary, open(os.path.join(d, "summary.json"), "w"), indent=1, ensure_ascii=False)
        vol.commit()
        sp = sorted(r["total_s"] for r in rows if not r["is_listen"]) or [0]
        done[cid] = {"chunks": len(rows), "speak_p50": sp[len(sp) // 2], "max_late": max(r["late_s"] for r in rows)}
        print("CLIP", cid, json.dumps(done[cid]))
    return {"gpu": gpu, "decode": decode, "clips": done}


@app.local_entrypoint()
def main(clips: str = ""):
    print(json.dumps(matched.remote([c for c in clips.split(",") if c] or None)))
