"""How many MiniCPM-o 4.5 conversations fit on one GPU in real time?

Starts N independent sessions on one GPU, each in its own process with its own copy
of the model (23 GB in BF16), feeds each the same 45 s clip at real-time pace (one
1 s chunk per second, starts staggered by 1/N s) and logs the compute and lateness
of every chunk. A session keeps up if its chunks finish before the next one arrives.

    modal run modal/2026-12-13-concurrency.py::main              # N = 1, 2, 3 on A100 80GB and H100
    modal run modal/2026-12-13-concurrency.py::main --gpu H100 --ns 1,2,3

Results: results/raw/runs/concurrency/<gpu>.json. Cost guard: hard timeout per GPU
function, no retries, no volumes (weights are baked into the image at build time).
"""

import json
import os
import time

import modal

MODEL_ID = "openbmb/MiniCPM-o-4_5"
MODEL_REVISION = "fb09628e98b1f55d8d5b863e0eccfcdd11bff499"
MODEL_DIR = "/model"
CLIP = "q2_turns_1"
TIMEOUT_S = 35 * 60

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS_LOCAL = os.path.join(HERE, "..", "results", "raw", "clips")
REF_LOCAL = os.path.join(HERE, "..", "data", "ref_en_dlc_1.wav")
OUT_LOCAL = os.path.join(HERE, "..", "results", "raw", "runs", "concurrency")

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
app = modal.App("livex-minicpm-o-concurrency")

WORKER = r'''
import json, math, os, subprocess, sys, tempfile, time
import numpy as np, soundfile as sf, torch, librosa
from PIL import Image
from transformers import AutoModel

idx, n, out_path = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
SR = 16000
meta = {c["id"]: c for c in json.load(open("/clips/manifest.json"))["clips"]}["CLIP"]
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/clips/" + meta["mp4"], "-vf", "fps=1", td + "/f_%06d.jpg"], check=True)
    frames = [Image.open(os.path.join(td, f)).convert("RGB") for f in sorted(os.listdir(td))]
wav, _ = sf.read("/clips/" + meta["wav"], dtype="float32")
k = math.ceil(len(wav) / SR); wav = np.pad(wav, (0, k * SR - len(wav)))
audio = [wav[i * SR:(i + 1) * SR] for i in range(k)]; frames = (frames + [frames[-1]] * k)[:k]

model = AutoModel.from_pretrained("MODEL_DIR", trust_remote_code=True, attn_implementation="sdpa", torch_dtype=torch.bfloat16,
                                  init_vision=True, init_audio=True, init_tts=True)
model.eval().cuda(); model.init_tts()
duplex = model.as_duplex()
ref, _ = librosa.load("/ref_en.wav", sr=SR, mono=True)
torch.manual_seed(idx)
duplex.prepare(prefix_system_prompt="Streaming Omni Conversation.", ref_audio=ref, prompt_wav_path="/ref_en.wav")
# warm-up on one chunk, then reset the session
duplex.streaming_prefill(audio_waveform=audio[0], frame_list=[frames[0]], max_slice_nums=1, batch_vision_feed=False)
duplex.streaming_generate(prompt_wav_path="/ref_en.wav", max_new_speak_tokens_per_chunk=20, decode_mode="sampling")
duplex.prepare(prefix_system_prompt="Streaming Omni Conversation.", ref_audio=ref, prompt_wav_path="/ref_en.wav")
torch.cuda.synchronize()
open(f"/tmp/ready_{idx}", "w").close()
while not os.path.exists("/tmp/go"):
    time.sleep(0.01)
t_go = float(open("/tmp/go").read()) + idx / n
rows = []
for i in range(len(audio)):
    arrive = t_go + i + 1.0          # chunk i is complete at the end of its second
    while time.time() < arrive:
        time.sleep(0.002)
    a = time.time()
    duplex.streaming_prefill(audio_waveform=audio[i], frame_list=[frames[i]], max_slice_nums=1, batch_vision_feed=False)
    res = duplex.streaming_generate(prompt_wav_path="/ref_en.wav", max_new_speak_tokens_per_chunk=20, decode_mode="sampling")
    torch.cuda.synchronize()
    b = time.time()
    rows.append({"chunk": i, "compute_s": round(b - a, 4), "late_s": round(b - arrive, 4), "is_listen": bool(res.get("is_listen")), "text": res.get("text") or ""})
json.dump({"idx": idx, "n": n, "rows": rows, "vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2)}, open(out_path, "w"))
'''.replace("MODEL_DIR", MODEL_DIR).replace("CLIP", CLIP)


@app.function(image=image, gpu="A100-80GB", timeout=TIMEOUT_S, cpu=8, memory=96 * 1024)
def sweep(ns: list) -> dict:
    import subprocess
    import sys

    import torch

    open("/tmp/worker.py", "w").write(WORKER)
    out = {"gpu": torch.cuda.get_device_name(0), "clip": CLIP, "runs": {}}
    for n in ns:
        for f in os.listdir("/tmp"):
            if f.startswith(("ready_", "go", "res_")):
                os.remove(os.path.join("/tmp", f))
        procs = [subprocess.Popen([sys.executable, "/tmp/worker.py", str(i), str(n), f"/tmp/res_{i}.json"]) for i in range(n)]
        t0 = time.time()
        while sum(os.path.exists(f"/tmp/ready_{i}") for i in range(n)) < n:
            if any(p.poll() not in (None, 0) for p in procs):
                break
            if time.time() - t0 > 15 * 60:
                break
            time.sleep(0.5)
        if sum(os.path.exists(f"/tmp/ready_{i}") for i in range(n)) < n:
            for p in procs:
                p.kill()
            out["runs"][str(n)] = {"error": "workers failed to start", "codes": [p.poll() for p in procs]}
            print(n, "FAILED to start")
            continue
        open("/tmp/go", "w").write(str(time.time() + 1.0))
        for p in procs:
            p.wait(timeout=10 * 60)
        res = [json.load(open(f"/tmp/res_{i}.json")) for i in range(n) if os.path.exists(f"/tmp/res_{i}.json")]
        out["runs"][str(n)] = res
        # also print the raw rows, so they survive even if the return value can't be fetched
        print("RESULT_JSON " + json.dumps({"gpu": out["gpu"], "n": n, "sessions": res}))
        allc = sorted(r["compute_s"] for s in res for r in s["rows"][1:])
        print(n, "sessions: compute p50", allc[len(allc) // 2], "p95", allc[int(len(allc) * 0.95)],
              "max late", max(r["late_s"] for s in res for r in s["rows"]))
    return out


@app.local_entrypoint()
def main(gpus: str = "A100-80GB,H100", ns: str = "1,2,3"):
    os.makedirs(OUT_LOCAL, exist_ok=True)
    nl = [int(x) for x in ns.split(",")]
    calls = {g: sweep.with_options(gpu=g).spawn(nl) for g in gpus.split(",")}
    for g, c in calls.items():
        try:
            res = c.get()
        except Exception as e:  # noqa: BLE001
            # the rows are also in the app logs as RESULT_JSON lines; see eval/2026-12-13-compare.py --from-logs
            res = {"error": repr(e)}
        with open(os.path.join(OUT_LOCAL, f"{g}.json"), "w") as f:
            json.dump(res, f, indent=1, ensure_ascii=False)
        print("wrote", g)
