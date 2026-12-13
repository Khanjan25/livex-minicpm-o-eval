"""Where does a MiniCPM-o 4.5 speaking chunk spend its time: GPU math or overhead?

Replays one clip on one H100 at full speed, profiles every 1 s chunk with
torch.profiler, and reports per chunk the wall time, the time the GPU was actually
running kernels (union of kernel intervals), and how many kernels were launched.
If kernel time is a small part of wall time, the chunk is bound by Python and
launch overhead, not by the GPU.

    modal run modal/profile.py

Rows are printed as RESULT_JSON lines in the app logs and saved to
results/raw/runs/profile/H100.json when the return value can be fetched.
The first recorded run asked for "H100" and Modal placed it on an H200 (H200.json).
The function now asks for "H100!", which forbids that upgrade, times an unprofiled
pass on the same card first, and ends with one optimization attempt,
torch.compile in reduce-overhead mode, which uses CUDA graphs.
"""

import json
import os

import modal

MODEL_ID = "openbmb/MiniCPM-o-4_5"
MODEL_REVISION = "fb09628e98b1f55d8d5b863e0eccfcdd11bff499"
MODEL_DIR = "/model"
CLIP = "q2_turns_1"

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS_LOCAL = os.path.join(HERE, "..", "results", "raw", "clips")
REF_LOCAL = os.path.join(HERE, "..", "data", "ref_en_dlc_1.wav")
OUT_LOCAL = os.path.join(HERE, "..", "results", "raw", "runs", "profile")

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
app = modal.App("livex-minicpm-o-profile")


def union_us(intervals):
    total, end = 0, -1
    for s, e in sorted(intervals):
        if s > end:
            total += e - s
            end = e
        elif e > end:
            total += e - end
            end = e
    return total


@app.function(image=image, gpu="H100!", timeout=45 * 60, cpu=8, memory=64 * 1024)
def profile(compile_try: bool = True) -> dict:
    import math
    import subprocess
    import tempfile
    import time

    import librosa
    import numpy as np
    import soundfile as sf
    import torch
    from PIL import Image
    from torch.autograd import DeviceType
    from torch.profiler import ProfilerActivity
    from transformers import AutoModel

    SR = 16000
    meta = {c["id"]: c for c in json.load(open("/clips/manifest.json"))["clips"]}[CLIP]
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/clips/" + meta["mp4"], "-vf", "fps=1",
                        td + "/f_%06d.jpg"], check=True)
        frames = [Image.open(os.path.join(td, f)).convert("RGB") for f in sorted(os.listdir(td))]
    wav, _ = sf.read("/clips/" + meta["wav"], dtype="float32")
    k = math.ceil(len(wav) / SR)
    wav = np.pad(wav, (0, k * SR - len(wav)))
    audio = [wav[i * SR:(i + 1) * SR] for i in range(k)]
    frames = (frames + [frames[-1]] * k)[:k]

    model = AutoModel.from_pretrained(MODEL_DIR, trust_remote_code=True, attn_implementation="sdpa",
                                      torch_dtype=torch.bfloat16, init_vision=True, init_audio=True, init_tts=True)
    model.eval().cuda()
    model.init_tts()
    duplex = model.as_duplex()
    ref, _ = librosa.load("/ref_en.wav", sr=SR, mono=True)
    torch.manual_seed(0)

    def step(i):
        duplex.streaming_prefill(audio_waveform=audio[i], frame_list=[frames[i]], max_slice_nums=1,
                                 batch_vision_feed=False)
        r = duplex.streaming_generate(prompt_wav_path="/ref_en.wav", max_new_speak_tokens_per_chunk=20,
                                      decode_mode="sampling")
        torch.cuda.synchronize()
        return r

    def reset():
        torch.manual_seed(0)
        duplex.prepare(prefix_system_prompt="Streaming Omni Conversation.", ref_audio=ref, prompt_wav_path="/ref_en.wav")

    def timed_pass(label, limit_s=None):
        reset()
        t_start, out = time.time(), []
        for i in range(len(audio)):
            a = time.time()
            res = step(i)
            row = {"pass": label, "chunk": i, "is_listen": bool(res.get("is_listen")), "wall_s": round(time.time() - a, 4)}
            out.append(row)
            print("RESULT_PASS " + json.dumps(row))
            if limit_s and time.time() - t_start > limit_s:
                print("RESULT_NOTE " + json.dumps({"pass": label, "stopped_at_chunk": i, "reason": "time limit"}))
                break
        return out

    reset()
    step(0)
    # pass 1: plain timing on this card, no profiler, to compare with the profiled GPU busy time
    eager = timed_pass("eager")
    reset()

    rows, ops = [], {}
    for i in range(len(audio)):
        with torch.profiler.profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as prof:
            a = time.time()
            res = step(i)
            wall = time.time() - a
        kern = [e for e in prof.events() if e.device_type == DeviceType.CUDA]
        busy = union_us([(e.time_range.start, e.time_range.end) for e in kern]) / 1e6
        row = {"chunk": i, "is_listen": bool(res.get("is_listen")), "wall_s": round(wall, 4),
               "gpu_busy_s": round(busy, 4), "kernels": len(kern), "text": res.get("text") or ""}
        rows.append(row)
        print("RESULT_JSON " + json.dumps(row, ensure_ascii=False))
        if not row["is_listen"]:
            for e in prof.key_averages():
                if e.device_type == DeviceType.CPU:
                    d = ops.setdefault(e.key, [0, 0, 0.0])
                    d[0] += e.count
                    d[1] += e.self_cpu_time_total
                    d[2] += getattr(e, "self_device_time_total", 0)
    top = sorted(ops.items(), key=lambda kv: -kv[1][1])[:25]
    top = [{"op": k, "calls": v[0], "self_cpu_s": round(v[1] / 1e6, 3), "self_gpu_s": round(v[2] / 1e6, 3)}
           for k, v in top]
    print("RESULT_TOP " + json.dumps(top))
    # pass 3: one optimization attempt. torch.compile in reduce-overhead mode wraps the language
    # model in CUDA graphs, which is the fix the profile points to. Two timed passes, so the
    # second shows the steady state after compiling.
    compiled = []
    if compile_try:
        t0 = time.time()
        try:
            model.llm = torch.compile(model.llm, mode="reduce-overhead", dynamic=False)
            compiled = timed_pass("compiled_first", limit_s=12 * 60) + timed_pass("compiled_second", limit_s=8 * 60)
        except Exception as e:  # noqa: BLE001
            print("RESULT_NOTE " + json.dumps({"pass": "compiled", "error": repr(e)[:500]}))
        print("RESULT_NOTE " + json.dumps({"pass": "compiled", "total_s": round(time.time() - t0, 1)}))
    return {"gpu": torch.cuda.get_device_name(0), "clip": CLIP, "rows": rows, "top_ops_speaking": top,
            "eager": eager, "compiled": compiled}


@app.local_entrypoint()
def main():
    os.makedirs(OUT_LOCAL, exist_ok=True)
    try:
        res = profile.remote()
    except Exception as e:  # noqa: BLE001
        res = {"error": repr(e)}
    with open(os.path.join(OUT_LOCAL, "H100.json"), "w") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    print("wrote profile")
