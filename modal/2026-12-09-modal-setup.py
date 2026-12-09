"""MiniCPM-o 4.5 on Modal: image, weight download to a Volume, smoke test.

DRAFT 2026-12-09. NOT RUN YET. Running any of this spends Modal credit:
get Khanjan's approval first.

Usage (from the repo root, after `pip install modal==1.7.0 && modal setup`):

    # 1) download weights once into the Volume (CPU only, ~21 GB)
    modal run modal/2026-12-09-modal-setup.py::download

    # 2) smoke test on the default GPU (L40S), 20 one-second duplex chunks
    modal run modal/2026-12-09-modal-setup.py::smoke

    # 3) same smoke test on another GPU, e.g. the final latency check
    modal run modal/2026-12-09-modal-setup.py::smoke --gpu H100 --chunks 30

What the smoke test checks:
    a) the pinned stack imports (transformers 4.51.0, minicpmo-utils, librosa)
    b) the model loads in BF16 with vision + audio + TTS and reports VRAM
    c) a one-image text question works in turn-based (half-duplex) mode
    d) full-duplex replay of the official sample video for N chunks, with
       per-chunk wall time, LISTEN/SPEAK decisions and text, saved as JSON
       to a results Volume

Version choices (see docs/2026-12-09-research-summary.md):
    - Python 3.10 + transformers==4.51.0: model card says "tested on Python 3.10";
      other transformers versions "may have compatibility issues".
    - torch/torchaudio 2.8.0 (cu128): upper bound allowed by the model card
      (torch>=2.3.0,<=2.8.0) and the exact version in the official demo Dockerfile.
    - minicpmo-utils[all]==1.0.6: model card pins >=1.0.5,<=1.0.6.
    - setuptools<81: minicpmo-utils pins librosa==0.9.0, which imports
      pkg_resources; the demo repo reports librosa 0.9.x crashing on new
      setuptools. (guess: keeping an older setuptools avoids it; the smoke
      test's import step verifies.)
    - attn_implementation="sdpa": avoids compiling flash-attn in the image.
"""

import json
import os
import time

import modal

# ---------------------------------------------------------------- constants
APP_NAME = "livex-minicpm-o-eval"
MODEL_ID = "openbmb/MiniCPM-o-4_5"
# Pin the exact weights revision read from the HF API on 2026-12-09
# (lastModified 2026-11-09). Change only on purpose.
MODEL_REVISION = "fb09628e98b1f55d8d5b863e0eccfcdd11bff499"

WEIGHTS_VOLUME_NAME = "minicpm-o-45-weights"
RESULTS_VOLUME_NAME = "minicpm-o-45-results"
WEIGHTS_DIR = "/weights"
MODEL_DIR = f"{WEIGHTS_DIR}/MiniCPM-o-4_5"
RESULTS_DIR = "/results"

DEFAULT_GPU = "L40S"

# ---------------------------------------------------------------- image
image = (
    modal.Image.debian_slim(python_version="3.10")
    .apt_install("ffmpeg", "libsndfile1", "git")
    .pip_install("setuptools<81", "wheel")
    .pip_install(
        "torch==2.8.0",
        "torchaudio==2.8.0",
        index_url="https://download.pytorch.org/whl/cu128",
    )
    .pip_install(
        "transformers==4.51.0",
        "accelerate==1.12.0",
        "minicpmo-utils[all]==1.0.6",
        "huggingface_hub[hf_transfer]>=0.30,<1.0",
        "soundfile",
    )
    .env(
        {
            "HF_HUB_ENABLE_HF_TRANSFER": "1",
            "HF_HOME": f"{WEIGHTS_DIR}/hf_home",
            "TOKENIZERS_PARALLELISM": "false",
        }
    )
)

app = modal.App(APP_NAME, image=image)

weights_volume = modal.Volume.from_name(WEIGHTS_VOLUME_NAME, create_if_missing=True)
results_volume = modal.Volume.from_name(RESULTS_VOLUME_NAME, create_if_missing=True)


# ---------------------------------------------------------------- download
@app.function(
    volumes={WEIGHTS_DIR: weights_volume},
    cpu=4,
    memory=8 * 1024,
    timeout=60 * 60,
)
def download(force: bool = False) -> dict:
    """Download the pinned weights snapshot into the Volume (CPU only)."""
    from huggingface_hub import snapshot_download

    marker = os.path.join(MODEL_DIR, ".revision")
    if not force and os.path.exists(marker):
        with open(marker) as f:
            if f.read().strip() == MODEL_REVISION:
                print(f"Already present at {MODEL_DIR} (revision {MODEL_REVISION})")
                return {"status": "cached", "path": MODEL_DIR}

    t0 = time.time()
    snapshot_download(
        repo_id=MODEL_ID,
        revision=MODEL_REVISION,
        local_dir=MODEL_DIR,
        # The model is not gated; no HF token needed. If downloads get
        # rate-limited, add secrets=[modal.Secret.from_name("huggingface")].
    )
    with open(marker, "w") as f:
        f.write(MODEL_REVISION)
    weights_volume.commit()

    total = 0
    for root, _, files in os.walk(MODEL_DIR):
        for name in files:
            total += os.path.getsize(os.path.join(root, name))
    info = {
        "status": "downloaded",
        "path": MODEL_DIR,
        "revision": MODEL_REVISION,
        "size_gb": round(total / 1e9, 2),
        "seconds": round(time.time() - t0, 1),
    }
    print(json.dumps(info, indent=2))
    return info


# ---------------------------------------------------------------- smoke test
@app.function(
    gpu=DEFAULT_GPU,
    volumes={WEIGHTS_DIR: weights_volume, RESULTS_DIR: results_volume},
    cpu=4,
    memory=32 * 1024,
    timeout=45 * 60,
)
def smoke_test(chunks: int = 20, video: str = "assets/omni_duplex1.mp4") -> dict:
    import platform

    import torch

    report: dict = {"started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    # a) environment ------------------------------------------------------
    import librosa  # noqa: F401  (checks the librosa/setuptools issue)
    import transformers

    report["env"] = {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "transformers": transformers.__version__,
        "librosa": librosa.__version__,
        "gpu": torch.cuda.get_device_name(0),
        "gpu_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1),
        "model_revision": MODEL_REVISION,
    }
    print(json.dumps(report["env"], indent=2))
    assert os.path.exists(os.path.join(MODEL_DIR, "config.json")), (
        "Weights missing: run the `download` function first."
    )

    # b) load ------------------------------------------------------------------
    from transformers import AutoModel

    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    model = AutoModel.from_pretrained(
        MODEL_DIR,
        trust_remote_code=True,
        attn_implementation="sdpa",
        torch_dtype=torch.bfloat16,
        init_vision=True,
        init_audio=True,
        init_tts=True,
    )
    model.eval().cuda()
    model.init_tts()
    report["load_s"] = round(time.time() - t0, 1)
    report["vram_after_load_gb"] = round(torch.cuda.memory_allocated() / 2**30, 2)
    print(f"Loaded in {report['load_s']} s, VRAM {report['vram_after_load_gb']} GB")

    # c) turn-based image question (text only) ---------------------------------
    from PIL import Image

    img_path = os.path.join(MODEL_DIR, "assets/fossil.png")
    if os.path.exists(img_path):
        img = Image.open(img_path).convert("RGB")
        t0 = time.time()
        answer = model.chat(
            msgs=[{"role": "user", "content": [img, "What is in this image? One sentence."]}],
            max_new_tokens=64,
            do_sample=False,
            enable_thinking=False,
        )
        report["image_qa"] = {"answer": str(answer), "seconds": round(time.time() - t0, 2)}
        print("Image QA:", report["image_qa"])
    else:
        report["image_qa"] = {"skipped": f"{img_path} not found"}

    # d) full-duplex replay ---------------------------------------------------
    import librosa as _librosa
    from minicpmo.utils import get_video_frame_audio_segments

    duplex = model.as_duplex()
    video_path = os.path.join(MODEL_DIR, video)
    ref_audio_path = os.path.join(MODEL_DIR, "assets/HT_ref_audio.wav")
    ref_audio, _ = _librosa.load(ref_audio_path, sr=16000, mono=True)

    frames, audio_segments, stacked = get_video_frame_audio_segments(
        video_path, stack_frames=1, use_ffmpeg=True, adjust_audio_length=True
    )
    duplex.prepare(
        prefix_system_prompt="Streaming Omni Conversation.",
        ref_audio=ref_audio,
        prompt_wav_path=ref_audio_path,
    )

    n = min(chunks, len(audio_segments)) if chunks > 0 else len(audio_segments)
    log = []
    for i in range(n):
        frame_list = []
        if i < len(frames) and frames[i] is not None:
            frame_list.append(frames[i])
        if stacked is not None and i < len(stacked) and stacked[i] is not None:
            frame_list.append(stacked[i])

        torch.cuda.synchronize()
        t0 = time.perf_counter()
        duplex.streaming_prefill(
            audio_waveform=audio_segments[i],
            frame_list=frame_list,
            max_slice_nums=1,
            batch_vision_feed=False,
        )
        t1 = time.perf_counter()
        result = duplex.streaming_generate(
            prompt_wav_path=ref_audio_path,
            max_new_speak_tokens_per_chunk=20,
            decode_mode="sampling",
        )
        torch.cuda.synchronize()
        t2 = time.perf_counter()

        wav = result.get("audio_waveform")
        row = {
            "chunk": i,
            "prefill_s": round(t1 - t0, 4),
            "generate_s": round(t2 - t1, 4),
            "total_s": round(t2 - t0, 4),
            "is_listen": bool(result.get("is_listen")),
            "text": result.get("text"),
            "end_of_turn": result.get("end_of_turn"),
            "model_time": result.get("current_time"),
            "audio_samples": 0 if wav is None else int(len(wav)),
        }
        log.append(row)
        print(
            f"[{i:03d}] {row['total_s']:.3f}s "
            + ("listen" if row["is_listen"] else f"speak> {row['text']}")
        )

    totals = sorted(r["total_s"] for r in log)

    def pct(p: float) -> float:
        return totals[min(len(totals) - 1, int(round(p / 100 * (len(totals) - 1))))]

    report["duplex"] = {
        "video": video,
        "chunks": n,
        "p50_s": pct(50),
        "p95_s": pct(95),
        "max_s": totals[-1],
        "deadline_misses_over_1s": sum(t > 1.0 for t in totals),
        "speak_chunks": sum(not r["is_listen"] for r in log),
        # The first chunk includes warm-up; Q1 will report it separately.
    }
    report["vram_peak_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    print(json.dumps(report["duplex"], indent=2), "peak VRAM GB:", report["vram_peak_gb"])

    # save ---------------------------------------------------------------------
    gpu_tag = report["env"]["gpu"].replace(" ", "_")
    run_id = time.strftime("%Y-%m-%d-%H%M%S") + f"-smoke-{gpu_tag}"
    out_dir = os.path.join(RESULTS_DIR, run_id)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "summary.json"), "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "chunks.jsonl"), "w") as f:
        for row in log:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    results_volume.commit()
    report["saved_to"] = f"{RESULTS_VOLUME_NAME}:{run_id}"
    return report


# ---------------------------------------------------------------- entrypoints
@app.local_entrypoint()
def smoke(gpu: str = DEFAULT_GPU, chunks: int = 20):
    """Run the smoke test on the chosen GPU and save the summary locally."""
    fn = smoke_test if gpu == DEFAULT_GPU else smoke_test.with_options(gpu=gpu)
    report = fn.remote(chunks=chunks)
    os.makedirs("results", exist_ok=True)
    path = os.path.join("results", f"{time.strftime('%Y-%m-%d')}-smoke-{gpu}.json")
    with open(path, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"Saved {path}. Copy on Modal: {report.get('saved_to')}")
    print("Fetch per-chunk logs with: modal volume get "
          f"{RESULTS_VOLUME_NAME} <run-id>/chunks.jsonl results/")
