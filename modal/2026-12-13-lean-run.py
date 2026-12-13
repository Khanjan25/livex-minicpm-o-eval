"""Lean test run for MiniCPM-o 4.5 on Modal: synthetic clips, duplex replay, speed.

Runs the whole lean plan server-side, so the laptop can sleep:

    modal run --detach modal/2026-12-13-lean-run.py::lean            # full run
    modal run --detach modal/2026-12-13-lean-run.py::lean --dry-run  # clips + plan only, no GPU

    modal run modal/2026-12-13-lean-run.py::status       # spend so far + finished runs
    modal volume get minicpm-o-45-results / results/raw   # fetch everything afterwards

Cost controls (see docs/2026-12-13-lean-run.md):
    - BUDGET_CAP_USD: before every paid step the orchestrator checks the larger of
      (a) Modal's own metered cost for this billing cycle and (b) its own estimate,
      plus the step's worst case (its timeout x price). If that passes the cap, the
      step is skipped, never squeezed in.
    - Every function has a timeout; containers scale to zero; no retries on paid steps.
    - Results are written and committed to the Volume after every run, so a crash
      loses at most one run.

Clips: no webcam footage exists, so clips are rendered stills plus a synthetic
English voice (Kokoro-82M TTS, espeak-ng fallback). Specs: data/2026-12-13-clip-specs.json.
"""

import json
import math
import os
import time
from datetime import datetime, timezone

import modal

# ---------------------------------------------------------------- constants
APP_NAME = "livex-minicpm-o-lean"
MODEL_ID = "openbmb/MiniCPM-o-4_5"
MODEL_REVISION = "fb09628e98b1f55d8d5b863e0eccfcdd11bff499"

WEIGHTS_VOLUME_NAME = "minicpm-o-45-weights"
RESULTS_VOLUME_NAME = "minicpm-o-45-results"
WEIGHTS_DIR = "/weights"
MODEL_DIR = f"{WEIGHTS_DIR}/MiniCPM-o-4_5"
RESULTS_DIR = "/results"
CLIPS_DIR = f"{RESULTS_DIR}/clips"
RUNS_DIR = f"{RESULTS_DIR}/runs"

BUDGET_CAP_USD = 25.0
# Container price per hour = GPU + 4 CPU cores + 32 GiB RAM (modal.com/pricing, 2026-12-09),
# rounded up. Used for the orchestrator's own estimate and worst-case checks.
PRICE_PER_HOUR = {"L40S": 2.45, "A100-80GB": 3.15, "H100": 4.75, "CPU": 0.25}

SPEC_PATH_LOCAL = os.path.join(os.path.dirname(__file__), "..", "data", "2026-12-13-clip-specs.json")

# ---------------------------------------------------------------- images
gpu_image = (
    modal.Image.debian_slim(python_version="3.11")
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

tts_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "espeak-ng", "fonts-dejavu-core", "libsndfile1")
    .pip_install("torch==2.8.0", index_url="https://download.pytorch.org/whl/cpu")
    .pip_install("kokoro==0.9.4", "soundfile", "pillow", "numpy<2.3", "requests")
    # Fetch TTS weights, voices and the spaCy model at build time, so a broken
    # TTS shows up as a cheap build error, not inside a paid run.
    .run_commands(
        "python -m spacy download en_core_web_sm || true",
        "python -c \"from kokoro import KPipeline; "
        "[KPipeline(lang_code=l) for l in 'ab']; "
        "p=KPipeline(lang_code='a'); "
        "[p.load_voice(v) for v in ['af_heart','am_adam','af_bella','am_michael']]; "
        "q=KPipeline(lang_code='b'); q.load_voice('bf_emma')\" || true",
    )
)

app = modal.App(APP_NAME)
weights_volume = modal.Volume.from_name(WEIGHTS_VOLUME_NAME, create_if_missing=True)
results_volume = modal.Volume.from_name(RESULTS_VOLUME_NAME, create_if_missing=True)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ================================================================ weights
@app.function(image=gpu_image, volumes={WEIGHTS_DIR: weights_volume}, cpu=4, memory=8 * 1024, timeout=60 * 60)
def download() -> dict:
    from huggingface_hub import snapshot_download

    marker = os.path.join(MODEL_DIR, ".revision")
    if os.path.exists(marker) and open(marker).read().strip() == MODEL_REVISION:
        return {"status": "cached"}
    t0 = time.time()
    snapshot_download(repo_id=MODEL_ID, revision=MODEL_REVISION, local_dir=MODEL_DIR)
    with open(marker, "w") as f:
        f.write(MODEL_REVISION)
    weights_volume.commit()
    return {"status": "downloaded", "seconds": round(time.time() - t0, 1)}


# ================================================================ clips
W, H = 640, 480
SR_IN = 16000


def _font(size):
    from PIL import ImageFont

    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def render_scene(scene: dict, cache: dict):
    """Render a scene description to a 640x480 RGB PIL image."""
    from PIL import Image, ImageDraw

    if "photo" in scene:
        url = scene["photo"]
        if url not in cache:
            import io

            import requests

            r = requests.get(url, timeout=60)
            r.raise_for_status()
            cache[url] = Image.open(io.BytesIO(r.content)).convert("RGB").resize((W, H))
        return cache[url].copy()

    img = Image.new("RGB", (W, H), tuple(scene.get("bg", [200, 200, 200])))
    d = ImageDraw.Draw(img)
    # a simple "webcam" person: shoulders and head, centred
    if scene.get("person"):
        d.rounded_rectangle([170, 300, 470, 520], radius=60, fill=(55, 80, 120))  # torso
        d.rectangle([290, 260, 350, 310], fill=(224, 180, 150))  # neck
        d.ellipse([245, 110, 395, 280], fill=(224, 180, 150))  # head
        d.ellipse([245, 95, 395, 190], fill=(60, 40, 30))  # hair
        d.ellipse([285, 185, 300, 200], fill=(30, 30, 30))
        d.ellipse([340, 185, 355, 200], fill=(30, 30, 30))
        d.arc([295, 215, 345, 250], 20, 160, fill=(120, 40, 40), width=4)
    if scene.get("hand"):
        d.ellipse([470, 300, 550, 400], fill=(224, 180, 150))  # open, empty hand
        for i in range(4):
            d.rounded_rectangle([475 + i * 18, 255, 490 + i * 18, 315], radius=7, fill=(224, 180, 150))
    if scene.get("card"):
        text = scene["card"]
        d.rectangle([180, 300, 460, 440], fill=(250, 250, 250), outline=(20, 20, 20), width=4)
        f = _font(72 if len(text) <= 5 else 54)
        tw, th = d.textbbox((0, 0), text, font=f)[2:]
        d.text((320 - tw / 2, 370 - th / 2 - 6), text, font=f, fill=(10, 10, 10))
        d.ellipse([160, 400, 210, 450], fill=(224, 180, 150))  # hands holding the card
        d.ellipse([430, 400, 480, 450], fill=(224, 180, 150))
    for kind, color, n in scene.get("shapes", []):
        color = tuple(color)
        if kind == "circle":
            xs = [W * (i + 1) / (n + 1) for i in range(n)]
            for x in xs:
                d.ellipse([x - 55, 180, x + 55, 290], fill=color)
        elif kind == "triangle":
            d.polygon([(520, 180), (450, 320), (590, 320)], fill=color)
    return img


class Voice:
    """Kokoro-82M TTS with an espeak-ng fallback. Returns float32 mono at 16 kHz."""

    def __init__(self):
        self.engine = "kokoro"
        self.pipes = {}
        try:
            from kokoro import KPipeline

            self.pipes["a"] = KPipeline(lang_code="a")
            self.pipes["b"] = KPipeline(lang_code="b")
        except Exception as e:  # noqa: BLE001
            print("Kokoro unavailable, falling back to espeak-ng:", repr(e))
            self.engine = "espeak-ng"

    def say(self, text: str, voice: str = "af_heart"):
        import numpy as np

        if self.engine == "kokoro":
            pipe = self.pipes["b" if voice.startswith("b") else "a"]
            parts = [a.numpy() if hasattr(a, "numpy") else np.asarray(a) for _, _, a in pipe(text, voice=voice)]
            wav = np.concatenate(parts).astype(np.float32)
            return _resample(wav, 24000, SR_IN)
        import subprocess
        import tempfile

        import soundfile as sf

        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            v = "en-us+m3" if voice.startswith("am") else "en-us+f3"
            subprocess.run(["espeak-ng", "-v", v, "-s", "160", "-w", tmp.name, text], check=True)
            wav, sr = sf.read(tmp.name, dtype="float32")
        return _resample(wav, sr, SR_IN)


def _resample(wav, sr_from: int, sr_to: int):
    import numpy as np

    if sr_from == sr_to:
        return wav.astype(np.float32)
    n = int(round(len(wav) * sr_to / sr_from))
    x_old = np.linspace(0, 1, len(wav), endpoint=False)
    x_new = np.linspace(0, 1, n, endpoint=False)
    return np.interp(x_new, x_old, wav).astype(np.float32)


BABBLE_LINES = [
    "So I told him we would meet at the coffee place near the station around nine.",
    "The flight was delayed again, and nobody at the counter could tell us why.",
    "Did you see the game last night? The last two minutes were unbelievable.",
    "My sister is moving to Denver next month, so we are helping her pack this weekend.",
    "I think the meeting got moved to Thursday, but let me check my calendar.",
    "We should grab lunch before boarding, the food on these planes is terrible.",
]


def make_babble(voice: "Voice", seconds: float):
    """Four overlapping talkers, normalized to RMS 1.0."""
    import numpy as np

    n = int(seconds * SR_IN)
    out = np.zeros(n, dtype=np.float32)
    voices = ["af_bella", "am_michael", "af_heart", "am_adam"]
    for k, v in enumerate(voices):
        track = np.zeros(0, dtype=np.float32)
        i = k
        while len(track) < n:
            track = np.concatenate([track, voice.say(BABBLE_LINES[i % len(BABBLE_LINES)], v), np.zeros(int(0.3 * SR_IN), np.float32)])
            i += 1
        offset = int(k * 0.7 * SR_IN)
        track = np.roll(track[:n], offset)
        out += track
    rms = float(np.sqrt(np.mean(out**2)) + 1e-9)
    return out / rms


def assemble_clip(clip: dict, spec: dict, voice: "Voice", out_dir: str, cache: dict) -> dict:
    """Build <id>.wav (16 kHz mono) + <id>.mp4 (5 fps, with audio) + manifest entry."""
    import subprocess

    import numpy as np
    import soundfile as sf

    scenes = spec["scenes"]
    default_voice = clip.get("voice", "af_heart")
    audio = []
    timeline = []  # (t_start, t_end, scene_name)
    utterances, scene_changes, quiet_windows = [], [], []
    t = 0.0
    last_scene = None

    def add(a, scene_name):
        nonlocal t, last_scene
        dur = len(a) / SR_IN
        if scene_name != last_scene:
            scene_changes.append({"t": round(t, 3), "scene": scene_name})
            last_scene = scene_name
        timeline.append((t, t + dur, scene_name))
        audio.append(a.astype(np.float32))
        t += dur

    for seg in clip["segments"]:
        scene = seg["scene"]
        seg_start = t
        if "say" in seg:
            speech = voice.say(seg["say"], seg.get("voice", default_voice)) * 0.5
            u_start = t
            add(speech, scene)
            utterances.append(
                {
                    "tag": seg.get("tag", "turn"),
                    "text": seg["say"],
                    "start": round(u_start, 3),
                    "end": round(t, 3),
                    "expect": seg.get("expect", []),
                    "expect_none": seg.get("expect_none", []),
                }
            )
            add(np.zeros(int(seg.get("then_silence", 6) * SR_IN), np.float32), scene)
        elif "babble" in seg:
            b = make_babble(voice, seg["babble"]) * (10 ** (seg.get("babble_gain_db", -18) / 20))
            add(b, scene)
        else:
            add(np.zeros(int(seg.get("silence", 3) * SR_IN), np.float32), scene)
        if seg.get("tag") in ("should_stay_quiet", "should_engage", "scene_change"):
            quiet_windows.append({"tag": seg["tag"], "start": round(seg_start, 3), "end": round(t, 3)})

    wav = np.concatenate(audio)
    # pad to whole seconds so every 1 s chunk is complete
    n_sec = math.ceil(len(wav) / SR_IN)
    wav = np.pad(wav, (0, n_sec * SR_IN - len(wav)))
    wav_path = os.path.join(out_dir, f"{clip['id']}.wav")
    sf.write(wav_path, np.clip(wav, -1, 1), SR_IN, subtype="PCM_16")

    # frames: one per 0.2 s, scene active at that instant
    frames_dir = os.path.join(out_dir, f"_frames_{clip['id']}")
    os.makedirs(frames_dir, exist_ok=True)
    rendered = {}
    fps = 5
    for i in range(n_sec * fps):
        ts = i / fps
        name = next((s for a, b, s in timeline if a <= ts < b), timeline[-1][2])
        if name not in rendered:
            rendered[name] = render_scene(scenes[name], cache)
        rendered[name].save(os.path.join(frames_dir, f"f_{i:06d}.jpg"), quality=92)
    mp4_path = os.path.join(out_dir, f"{clip['id']}.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(frames_dir, "f_%06d.jpg"),
         "-i", wav_path, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", mp4_path],
        check=True,
    )
    for f in os.listdir(frames_dir):
        os.remove(os.path.join(frames_dir, f))
    os.rmdir(frames_dir)

    return {
        "id": clip["id"],
        "group": clip["group"],
        "duration_s": n_sec,
        "wav": os.path.basename(wav_path),
        "mp4": os.path.basename(mp4_path),
        "utterances": utterances,
        "scene_changes": scene_changes,
        "windows": quiet_windows,
        "tts_engine": voice.engine,
        "synthetic": True,
    }


def make_noise_variant(src: dict, snr_db: float, voice: "Voice", out_dir: str) -> dict:
    """Mix four-talker babble into a clip's audio at the given speech-to-noise ratio."""
    import shutil
    import subprocess

    import numpy as np
    import soundfile as sf

    wav, _ = sf.read(os.path.join(out_dir, src["wav"]), dtype="float32")
    mask = np.zeros(len(wav), bool)
    for u in src["utterances"]:
        mask[int(u["start"] * SR_IN): int(u["end"] * SR_IN)] = True
    speech_rms = float(np.sqrt(np.mean(wav[mask] ** 2)) + 1e-9)
    babble = make_babble(voice, len(wav) / SR_IN)[: len(wav)]
    noisy = wav + babble * speech_rms * (10 ** (-snr_db / 20))
    peak = float(np.max(np.abs(noisy)))
    if peak > 0.99:
        noisy = noisy * (0.99 / peak)
    vid = f"{src['id']}_snr{int(snr_db)}"
    sf.write(os.path.join(out_dir, f"{vid}.wav"), noisy, SR_IN, subtype="PCM_16")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(out_dir, src["mp4"]), "-i", os.path.join(out_dir, f"{vid}.wav"),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", os.path.join(out_dir, f"{vid}.mp4")],
        check=True,
    )
    v = dict(src)
    v.update({"id": vid, "group": "noise", "wav": f"{vid}.wav", "mp4": f"{vid}.mp4", "noise_of": src["id"], "snr_db": snr_db})
    del shutil
    return v


@app.function(image=tts_image, volumes={RESULTS_DIR: results_volume}, cpu=4, memory=8 * 1024, timeout=40 * 60)
def build_clips(spec: dict) -> dict:
    os.makedirs(CLIPS_DIR, exist_ok=True)
    mpath = os.path.join(CLIPS_DIR, "manifest.json")
    if os.path.exists(mpath):
        old = json.load(open(mpath))
        if old.get("spec_version") == spec["version"]:
            print("clips already built for this spec version, reusing")
            return {"clips": len(old["clips"]), "total_seconds": sum(c["duration_s"] for c in old["clips"]), "tts_engine": old["tts_engine"], "reused": True}
    voice = Voice()
    cache: dict = {}
    manifest = {"built_utc": _now(), "spec_version": spec["version"], "tts_engine": voice.engine, "clips": []}
    by_id = {}
    for clip in spec["clips"]:
        try:
            entry = assemble_clip(clip, spec, voice, CLIPS_DIR, cache)
        except Exception as e:  # noqa: BLE001  (e.g. the COCO photo can't be fetched)
            print(f"Skipping {clip['id']}: {e!r}")
            continue
        for k in ("prompt", "also_prompts", "window_modes", "seeds"):
            if k in clip:
                entry[k] = clip[k]
        manifest["clips"].append(entry)
        by_id[clip["id"]] = entry
        print(f"built {clip['id']}: {entry['duration_s']} s, {len(entry['utterances'])} utterances")
    nv = spec.get("noise_variants", {})
    for cid in nv.get("source_clips", []):
        if cid in by_id:
            for snr in nv.get("snr_db", []):
                manifest["clips"].append(make_noise_variant(by_id[cid], snr, voice, CLIPS_DIR))
    with open(os.path.join(CLIPS_DIR, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    results_volume.commit()
    total = sum(c["duration_s"] for c in manifest["clips"])
    return {"clips": len(manifest["clips"]), "total_seconds": total, "tts_engine": voice.engine}


# ================================================================ replay
def _load_chunks(video_path: str, wav_path: str | None, n_max: int | None = None):
    """1 frame + 1 s of 16 kHz audio per chunk. Frames via ffmpeg fps=1 (as the
    official helper does for short videos), audio from the clean WAV when given."""
    import subprocess
    import tempfile

    import numpy as np
    import soundfile as sf
    from PIL import Image

    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_path, "-vf", "fps=1", os.path.join(td, "f_%06d.jpg")], check=True)
        frames = [Image.open(os.path.join(td, f)).convert("RGB") for f in sorted(os.listdir(td)) if f.endswith(".jpg")]
        if wav_path is None:
            wav_path = os.path.join(td, "a.wav")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_path, "-ac", "1", "-ar", str(SR_IN), wav_path], check=True)
        wav, sr = sf.read(wav_path, dtype="float32")
    assert sr == SR_IN, sr
    n = math.ceil(len(wav) / SR_IN)
    wav = np.pad(wav, (0, n * SR_IN - len(wav)))
    audio = [wav[i * SR_IN:(i + 1) * SR_IN] for i in range(n)]
    frames = (frames + [frames[-1]] * n)[:n]
    if n_max:
        audio, frames = audio[:n_max], frames[:n_max]
    return frames, audio


def _set_window(duplex, mode: str):
    """Set the sliding-window mode on an existing duplex object (the same thing
    as_duplex(sliding_window_mode=...) does in the official code)."""
    import sys

    dec = duplex.decoder
    cfg_cls = type(dec._window_config)
    cfg = cfg_cls(**{**dec._window_config.__dict__, "sliding_window_mode": mode})
    dec.set_window_config(cfg)
    dec.set_window_enabled(mode != "off")
    del sys
    return dec._window_config.sliding_window_mode


@app.function(
    image=gpu_image,
    gpu="L40S",
    volumes={WEIGHTS_DIR: weights_volume, RESULTS_DIR: results_volume},
    cpu=4,
    memory=32 * 1024,
    timeout=4 * 60 * 60,
)
def replay(jobs: list, batch_name: str, asr: bool = False, compile_model: bool = False, max_wall_s: float = 3.5 * 3600) -> dict:
    """Replay clips chunk by chunk through the official duplex API and log everything.

    jobs: [{"clip": id or "official:<path in model repo>", "prompt": text, "seed": int,
            "window": "off|basic|context", "max_chunks": int|None, "run_id": str}]
    """
    import platform
    import random
    import traceback

    import numpy as np
    import soundfile as sf
    import torch
    import transformers

    t_container = time.time()
    batch_dir = os.path.join(RUNS_DIR, batch_name)
    os.makedirs(batch_dir, exist_ok=True)
    env = {
        "python": platform.python_version(),
        "torch": str(torch.__version__),
        "transformers": str(transformers.__version__),
        "gpu": torch.cuda.get_device_name(0),
        "model_revision": MODEL_REVISION,
        "compile": compile_model,
    }
    print(json.dumps(env))

    from transformers import AutoModel

    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    model = AutoModel.from_pretrained(
        MODEL_DIR, trust_remote_code=True, attn_implementation="sdpa", torch_dtype=torch.bfloat16,
        init_vision=True, init_audio=True, init_tts=True,
    )
    model.eval().cuda()
    model.init_tts()
    env["load_s"] = round(time.time() - t0, 1)
    env["vram_after_load_gb"] = round(torch.cuda.memory_allocated() / 2**30, 2)
    if compile_model:
        t0 = time.time()
        model.llm = torch.compile(model.llm, mode="max-autotune-no-cudagraphs", dynamic=True)
        env["compile_call_s"] = round(time.time() - t0, 1)

    duplex = model.as_duplex()
    ref_audio_path = os.path.join(MODEL_DIR, "assets/HT_ref_audio.wav")
    import librosa

    ref_audio, _ = librosa.load(ref_audio_path, sr=16000, mono=True)
    manifest_path = os.path.join(CLIPS_DIR, "manifest.json")
    manifest = {c["id"]: c for c in json.load(open(manifest_path))["clips"]} if os.path.exists(manifest_path) else {}

    done = []
    for job in jobs:
        if time.time() - t_container > max_wall_s:
            print("Wall-time guard reached; skipping the rest of this batch.")
            break
        run_id = job["run_id"]
        run_dir = os.path.join(batch_dir, run_id)
        if os.path.exists(os.path.join(run_dir, "summary.json")):
            print(f"{run_id}: already done, skipping")
            done.append(run_id)
            continue
        os.makedirs(run_dir, exist_ok=True)
        try:
            clip = job["clip"]
            if clip.startswith("official:"):
                video_path, wav_path, meta = os.path.join(MODEL_DIR, clip.split(":", 1)[1]), None, {"id": clip}
            else:
                meta = manifest[clip]
                video_path, wav_path = os.path.join(CLIPS_DIR, meta["mp4"]), os.path.join(CLIPS_DIR, meta["wav"])
            frames, audio = _load_chunks(video_path, wav_path, job.get("max_chunks"))

            seed = int(job.get("seed", 0))
            random.seed(seed)
            np.random.seed(seed)
            torch.manual_seed(seed)
            torch.cuda.manual_seed_all(seed)
            window = _set_window(duplex, job.get("window", "off"))
            # optional per-job reference voice (path inside the results volume)
            job_ref_path, job_ref = ref_audio_path, ref_audio
            if job.get("ref_audio"):
                job_ref_path = os.path.join(RESULTS_DIR, job["ref_audio"])
                job_ref, _ = librosa.load(job_ref_path, sr=16000, mono=True)
            duplex.prepare(prefix_system_prompt=job["prompt"], ref_audio=job_ref, prompt_wav_path=job_ref_path)

            rows, out_audio = [], []
            torch.cuda.reset_peak_memory_stats()
            for i in range(len(audio)):
                torch.cuda.synchronize()
                a = time.perf_counter()
                duplex.streaming_prefill(audio_waveform=audio[i], frame_list=[frames[i]], max_slice_nums=1, batch_vision_feed=False)
                b = time.perf_counter()
                res = duplex.streaming_generate(prompt_wav_path=job_ref_path, max_new_speak_tokens_per_chunk=20, decode_mode="sampling")
                torch.cuda.synchronize()
                c = time.perf_counter()
                wav = res.get("audio_waveform")
                wav = np.zeros(0, np.float32) if wav is None else np.asarray(wav, dtype=np.float32).reshape(-1)
                if res.get("is_listen"):
                    wav = np.zeros(0, np.float32)  # listen chunks may return silence padding
                out_audio.append(wav)
                kv = None
                try:
                    kv = int(duplex.decoder.get_cache_length()) if hasattr(duplex.decoder, "get_cache_length") else None
                except Exception:  # noqa: BLE001
                    pass
                rows.append({
                    "chunk": i,
                    "prefill_s": round(b - a, 4),
                    "generate_s": round(c - b, 4),
                    "total_s": round(c - a, 4),
                    "is_listen": bool(res.get("is_listen")),
                    "text": res.get("text") or "",
                    "end_of_turn": bool(res.get("end_of_turn")),
                    "audio_s": round(len(wav) / 24000, 3),
                    "cost_llm": res.get("cost_llm"),
                    "cost_tts": res.get("cost_tts"),
                    "cost_token2wav": res.get("cost_token2wav"),
                    "kv_len": kv,
                })
            # playback timeline: chunk i's audio is ready at (i+1) s of input time and
            # plays after anything already queued (pure replay time, compute excluded)
            playback, cursor = [], 0.0
            for i, w in enumerate(out_audio):
                if len(w):
                    start = max(i + 1.0, cursor)
                    cursor = start + len(w) / 24000
                    playback.append([round(start, 3), round(cursor, 3), i])
            total_len = int((max([p[1] for p in playback], default=len(audio)) + 1) * 24000)
            track = np.zeros(total_len, np.float32)
            for (s, e, i) in playback:
                w = out_audio[i]
                k = int(s * 24000)
                track[k:k + len(w)] = w[: len(track) - k]
            sf.write(os.path.join(run_dir, "model_audio.wav"), track, 24000, subtype="PCM_16")
            with open(os.path.join(run_dir, "chunks.jsonl"), "w") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            summary = {
                "run_id": run_id, "batch": batch_name, "job": job, "env": env, "window_effective": window,
                "chunks": len(rows), "playback": playback, "clip_meta": meta,
                "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2), "finished_utc": _now(),
            }
            with open(os.path.join(run_dir, "summary.json"), "w") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
            done.append(run_id)
            tt = sorted(r["total_s"] for r in rows[1:]) or [0]
            print(f"{run_id}: {len(rows)} chunks, p50 {tt[len(tt)//2]:.3f}s, max {tt[-1]:.3f}s, "
                  f"speak {sum(not r['is_listen'] for r in rows)}")
        except Exception:  # noqa: BLE001  (log, keep going: one bad clip must not sink the batch)
            err = traceback.format_exc()
            print(f"{run_id} FAILED\n{err}")
            with open(os.path.join(run_dir, "error.txt"), "w") as f:
                f.write(err)
        results_volume.commit()

    asr_info = None
    if asr and done:
        asr_info = _transcribe_runs(batch_dir, done, model)
        results_volume.commit()

    out = {"batch": batch_name, "env": env, "done": done, "jobs": len(jobs), "wall_s": round(time.time() - t_container, 1), "asr": asr_info}
    with open(os.path.join(batch_dir, f"batch-{int(time.time())}.json"), "w") as f:
        json.dump(out, f, indent=2)
    results_volume.commit()
    # plain JSON types only: the orchestrator image has no torch to unpickle with
    return json.loads(json.dumps(out, default=str))


def _transcribe_runs(batch_dir: str, run_ids: list, model) -> dict:
    """Whisper-large-v3 transcripts of each model speaking turn (for WER vs the model's own text)."""
    import gc

    import numpy as np
    import soundfile as sf
    import torch

    try:
        del model
        gc.collect()
        torch.cuda.empty_cache()
        from transformers import pipeline

        asr = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3", torch_dtype=torch.float16, device="cuda:0")
        n = 0
        for rid in run_ids:
            rd = os.path.join(batch_dir, rid)
            summ = json.load(open(os.path.join(rd, "summary.json")))
            track, sr = sf.read(os.path.join(rd, "model_audio.wav"), dtype="float32")
            # merge playback pieces separated by < 0.6 s into turns
            turns = []
            for s, e, i in summ["playback"]:
                if turns and s - turns[-1][1] < 0.6:
                    turns[-1][1] = e
                    turns[-1][2].append(i)
                else:
                    turns.append([s, e, [i]])
            out = []
            for s, e, idx in turns:
                seg = track[int(s * sr): int(e * sr)]
                if len(seg) < sr * 0.3:
                    continue
                seg16 = np.interp(np.linspace(0, len(seg), int(len(seg) * 16000 / sr), endpoint=False), np.arange(len(seg)), seg).astype(np.float32)
                text = asr({"raw": seg16, "sampling_rate": 16000}, generate_kwargs={"task": "transcribe"}, return_timestamps=len(seg16) > 30 * 16000)["text"]
                out.append({"start": s, "end": e, "chunks": idx, "asr_text": text})
                n += 1
            with open(os.path.join(rd, "asr.json"), "w") as f:
                json.dump(out, f, indent=2, ensure_ascii=False)
        return {"turns_transcribed": n}
    except Exception as e:  # noqa: BLE001
        return {"error": repr(e)}


# ================================================================ planning
def plan_jobs(manifest_clips: list) -> dict:
    """The lean plan as concrete batches. Seeds: 2 for behaviour clips, 1 for long sessions."""
    prompts = json.load(open(SPEC_PATH_LOCAL))["prompts"] if os.path.exists(SPEC_PATH_LOCAL) else None
    return _plan(manifest_clips, prompts)


def _plan(clips: list, prompts: dict) -> dict:
    suite = []
    for c in clips:
        seeds = range(int(c.get("seeds", 2)))
        for pkey in [c.get("prompt", "default")] + c.get("also_prompts", []):
            for w in c.get("window_modes", ["off"]):
                for s in seeds:
                    suite.append({"clip": c["id"], "prompt": prompts[pkey], "prompt_key": pkey, "seed": s, "window": w,
                                  "run_id": f"{c['id']}__{pkey}__{w}__s{s}"})
    smoke = [
        {"clip": "official:assets/omni_duplex1.mp4", "prompt": prompts["default"], "prompt_key": "default", "seed": 0, "window": "off", "max_chunks": 20, "run_id": "smoke_official1"},
        {"clip": "v_text", "prompt": prompts["default"], "prompt_key": "default", "seed": 0, "window": "off", "run_id": "smoke_v_text"},
    ]
    speed_clips = ["q2_turns_1", "barge_1", "v_swap"]
    speed = [
        {"clip": "official:assets/omni_duplex1.mp4", "prompt": prompts["default"], "prompt_key": "default", "seed": 0, "window": "off", "run_id": "speed_official1"},
        {"clip": "official:assets/omni_duplex2.mp4", "prompt": prompts["default"], "prompt_key": "default", "seed": 0, "window": "off", "run_id": "speed_official2"},
    ] + [{"clip": c, "prompt": prompts["default"], "prompt_key": "default", "seed": 0, "window": "off", "run_id": f"speed_{c}"} for c in speed_clips if any(x["id"] == c for x in clips)]
    return {"smoke": smoke, "suite": suite, "speed": speed}


# ================================================================ orchestration
def _metered_cost() -> float | None:
    try:
        s = modal.Workspace.from_context().billing.summary()
        return float(s.metered_cost)
    except Exception as e:  # noqa: BLE001
        print("billing summary unavailable:", repr(e))
        return None


@app.function(image=modal.Image.debian_slim(python_version="3.11"), volumes={RESULTS_DIR: results_volume}, cpu=0.25, memory=512, timeout=10 * 60 * 60)
def orchestrate(spec: dict, prompts: dict, dry_run: bool = False, cap_usd: float = BUDGET_CAP_USD) -> dict:
    log_path = os.path.join(RESULTS_DIR, "orchestrator-log.jsonl")
    start_metered = _metered_cost()
    est_spent = 0.0

    def log(event: str, **kw):
        row = {"t": _now(), "event": event, "est_spent_usd": round(est_spent, 2), **kw}
        print(json.dumps(row))
        with open(log_path, "a") as f:
            f.write(json.dumps(row) + "\n")
        results_volume.commit()

    def spent_now() -> float:
        m = _metered_cost()
        delta = (m - start_metered) if (m is not None and start_metered is not None) else 0.0
        # never trust a lagging meter below our own estimate
        return max(est_spent, delta) + (start_metered or 0.0)

    def allowed(step: str, gpu: str, worst_case_h: float) -> bool:
        worst = PRICE_PER_HOUR[gpu] * worst_case_h
        now = spent_now()
        ok = now + worst <= cap_usd
        log("budget_check", step=step, spent_cycle_usd=round(now, 2), worst_case_usd=round(worst, 2), cap_usd=cap_usd, ok=ok)
        return ok

    def charge(gpu: str, seconds: float):
        nonlocal est_spent
        est_spent += PRICE_PER_HOUR[gpu] * seconds / 3600

    log("start", start_metered_cycle_usd=start_metered, dry_run=dry_run)

    # 1) weights (CPU) and clips (CPU)
    if not allowed("download+clips", "CPU", 2.0):
        log("stop", reason="budget")
        return {"stopped": "budget"}
    t = time.time()
    try:
        log("download", result=download.remote())
    except Exception as e:  # noqa: BLE001
        log("stop", reason=f"download failed: {e!r}")
        return {"stopped": "download"}
    charge("CPU", time.time() - t)
    t = time.time()
    try:
        log("clips", result=build_clips.remote(spec))
    except Exception as e:  # noqa: BLE001
        log("stop", reason=f"clips failed: {e!r}")
        return {"stopped": "clips"}
    charge("CPU", time.time() - t)

    import collections

    results_volume.reload()
    clips = json.load(open(os.path.join(CLIPS_DIR, "manifest.json")))["clips"]
    plan = _plan(clips, prompts)
    secs = collections.Counter()
    for j in plan["suite"]:
        secs[j["clip"]] += 1
    dur = {c["id"]: c["duration_s"] for c in clips}
    footage = sum(dur[k] * n for k, n in secs.items())
    log("plan", suite_runs=len(plan["suite"]), suite_footage_min=round(footage / 60, 1), speed_runs=len(plan["speed"]))
    if dry_run:
        log("stop", reason="dry run")
        return {"dry_run": True, "plan_runs": len(plan["suite"])}

    # 2) smoke test on L40S: must pass before anything else spends money
    if not allowed("smoke", "L40S", 0.75):
        log("stop", reason="budget")
        return {"stopped": "budget"}
    t = time.time()
    try:
        smoke = replay.with_options(timeout=45 * 60).remote(plan["smoke"], "smoke-L40S", max_wall_s=40 * 60)
    except Exception as e:  # noqa: BLE001
        smoke = {"done": [], "error": repr(e)}
    charge("L40S", time.time() - t)
    log("smoke", result=smoke)
    if len(smoke.get("done", [])) < len(plan["smoke"]):
        log("stop", reason="smoke test failed; not spending more. See runs/smoke-L40S/*/error.txt")
        return {"stopped": "smoke"}

    # 3) behaviour suite on L40S (+ Whisper transcripts at the end)
    if allowed("suite", "L40S", 4.0):
        t = time.time()
        try:
            suite = replay.with_options(timeout=4 * 60 * 60).remote(plan["suite"], "suite-L40S", asr=True, max_wall_s=3.4 * 3600)
        except Exception as e:  # noqa: BLE001
            suite = {"error": repr(e)}
        charge("L40S", time.time() - t)
        log("suite", result={k: v for k, v in suite.items() if k != "done"}, done=len(suite.get("done", [])))

    # 4) speed points (Q1): H100, then A100-80GB; one container each
    for gpu, tag in (("H100", "speed-H100"), ("A100-80GB", "speed-A100")):
        if not allowed(tag, gpu, 0.75):
            continue
        t = time.time()
        try:
            r = replay.with_options(gpu=gpu, timeout=45 * 60).remote(plan["speed"], tag, max_wall_s=40 * 60)
        except Exception as e:  # noqa: BLE001
            r = {"error": repr(e)}
        charge(gpu, time.time() - t)
        log(tag, result={k: v for k, v in r.items() if k != "done"}, done=len(r.get("done", [])))

    # 5) torch.compile on H100 (optional; only if budget allows; may simply fail)
    if allowed("speed-H100-compile", "H100", 0.75):
        t = time.time()
        try:
            r = replay.with_options(gpu="H100", timeout=45 * 60).remote(plan["speed"][:3], "speed-H100-compile", compile_model=True, max_wall_s=40 * 60)
        except Exception as e:  # noqa: BLE001
            r = {"error": repr(e)}
        charge("H100", time.time() - t)
        log("speed-H100-compile", result={k: v for k, v in r.items() if k != "done"}, done=len(r.get("done", [])))

    log("finished", spent_cycle_usd=round(spent_now(), 2))
    return {"finished": True, "est_spent_usd": round(est_spent, 2)}


# ================================================================ entrypoints
@app.local_entrypoint()
def lean(dry_run: bool = False, cap: float = BUDGET_CAP_USD):
    spec = json.load(open(SPEC_PATH_LOCAL))
    print(f"Starting orchestrator (dry_run={dry_run}, cap=${cap}). Use --detach so it survives a closed laptop.")
    print(orchestrate.remote(spec, spec["prompts"], dry_run=dry_run, cap_usd=cap))


@app.local_entrypoint()
def status():
    print("metered cost this cycle (USD):", _metered_cost())
    try:
        for line in results_volume.read_file("orchestrator-log.jsonl"):
            print(line.decode(errors="replace"), end="")
    except Exception as e:  # noqa: BLE001
        print("no log yet:", repr(e))


# ================================================================ follow-up: English reference voice
ENREF_LOCAL = os.path.join(os.path.dirname(__file__), "..", "data", "ref_en_dlc_1.wav")


@app.function(image=modal.Image.debian_slim(python_version="3.11"), volumes={RESULTS_DIR: results_volume}, cpu=0.25, memory=512, timeout=60 * 60)
def enref_run(prompts: dict, cap_usd: float = BUDGET_CAP_USD) -> dict:
    """Rerun a few clips with an English reference voice instead of the default one,
    to test whether the Chinese openers come from the voice prompt."""
    start = _metered_cost()
    worst = PRICE_PER_HOUR["L40S"] * 0.75
    if start is None or start + worst > cap_usd:
        return {"stopped": "budget", "metered": start}
    jobs = []
    for clip in ("p_silent_person", "q2_turns_1"):
        for pk in ("default", "kiosk"):
            for seed in (0, 1):
                jobs.append({"clip": clip, "prompt": prompts[pk], "prompt_key": pk, "seed": seed, "window": "off",
                             "ref_audio": "ref/ref_en_dlc_1.wav", "run_id": f"{clip}__{pk}__off__s{seed}"})
    r = replay.with_options(timeout=45 * 60).remote(jobs, "suite-L40S-enref", asr=True, max_wall_s=35 * 60)
    return {"start_metered": start, "result": {k: v for k, v in r.items() if k != "done"}, "done": r.get("done", [])}


@app.local_entrypoint()
def enref():
    spec = json.load(open(SPEC_PATH_LOCAL))
    with results_volume.batch_upload(force=True) as b:
        b.put_file(ENREF_LOCAL, "/ref/ref_en_dlc_1.wav")
    print(enref_run.remote(spec["prompts"]))
