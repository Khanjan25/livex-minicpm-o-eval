"""Cascaded baseline on the same clips: VAD, then ASR, then a vision LLM, then TTS.

This is the obvious alternative to a full-duplex model: Silero VAD decides when the
user has finished, Whisper large-v3-turbo transcribes the turn, Qwen3-VL-8B answers
from the transcript plus the latest camera frame, and Kokoro-82M speaks the first
sentence while the rest is still being written. Everything runs on one A100 80GB in
plain transformers, like the MiniCPM-o run, with no serving engine on either side.

    modal run modal/cascade-baseline.py::main --smoke   # one clip
    modal run modal/cascade-baseline.py::main           # all clips
    modal run modal/cascade-baseline.py::main --noise-only --vad-threshold 0.9

Results are written locally to results/raw/runs/cascade-A100/<clip>/.

Latency for one user turn, from the true end of speech:
    endpoint_s   VAD end-of-turn event minus the true end of speech (streamed in 32 ms frames)
    asr_s        Whisper on the turn's audio
    llm_s        Qwen3-VL until the first full sentence (or 60 characters) is written
    tts_s        Kokoro until the first audio of that sentence is ready
    wall_s       sum of the above plus the same 0.2 s playback buffer used for MiniCPM-o

Cost guard: one GPU function with a hard timeout. Worst case is the timeout times
the A100 80GB price, well under the cap. Nothing is retried. No volumes are created.
"""

import json
import os
import re
import time

import modal

APP_NAME = "livex-cascade-baseline"
GPU = "A100-80GB"
TIMEOUT_S = 75 * 60
LLM_ID = "Qwen/Qwen3-VL-8B-Instruct"
ASR_ID = "openai/whisper-large-v3-turbo"
SR = 16000
VAD_SILENCE_MS = 500
PLAYBACK_BUFFER_S = 0.2

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS_LOCAL = os.path.join(HERE, "..", "data", "clips")
OUT_LOCAL = os.path.join(HERE, "..", "results", "raw", "runs", "cascade-A100")

CLIPS = [
    "q2_turns_1", "q2_turns_2", "q2_turns_3", "q2_turns_4",
    "v_text", "v_digits", "v_count", "v_shape", "v_color", "v_cats", "v_empty_hand", "v_swap",
    "faq_1", "barge_1", "barge_2", "barge_3",
    "q2_turns_1_snr10", "q2_turns_1_snr0", "q2_turns_2_snr10", "q2_turns_2_snr0", "q2_turns_4_snr10", "q2_turns_4_snr0",
]

# MiniCPM-o's default prompt ("Streaming Omni Conversation.") is specific to it, so the
# cascade gets a plain equivalent. The kiosk and FAQ prompts are the same text.
BURST_CLIPS = ["q2_turns_1", "q2_turns_2", "q2_turns_3", "q2_turns_4", "v_text", "v_count", "v_color", "faq_1"]

PROMPTS = {
    "default": "You are a helpful assistant on a live video call. You can see the user through their camera. Answer briefly in spoken English.",
    "kiosk": "You are a friendly airport help-desk assistant on a video kiosk. Greet people who approach or wave, answer briefly in English, and stay quiet when nobody needs you.",
    "faq": "You are the help-desk assistant for Skyline Airport. Answer briefly in English. Facts: The lounge is on level 3 and opens at 5 am. The Wi-Fi password is SKY2026. Lost and found is next to gate 12.",
}

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "espeak-ng", "libsndfile1")
    .pip_install("torch==2.8.0", "torchaudio==2.8.0", "torchvision==0.23.0", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install(
        "transformers==4.57.1",
        "accelerate==1.12.0",
        "huggingface_hub[hf_transfer]>=0.34,<1.0",
        "kokoro==0.9.4",
        "silero-vad==6.0.0",
        "soundfile",
        "pillow",
        "numpy<2.3",
    )
    .run_commands(
        "python -m spacy download en_core_web_sm || true",
        "python -c \"from kokoro import KPipeline; p=KPipeline(lang_code='a'); p.load_voice('af_heart')\"",
    )
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "TOKENIZERS_PARALLELISM": "false"})
    # weights baked into the image: the download happens at build time on CPU, not on GPU time
    .run_commands(
        f"python -c \"from huggingface_hub import snapshot_download as s; s('{LLM_ID}'); s('{ASR_ID}')\"",
    )
    # noise suppression for the --denoise run, added last so the layers above stay cached
    .pip_install("speechbrain==1.0.3")
    .run_commands("python -c \"from huggingface_hub import snapshot_download as s; s('speechbrain/sepformer-wham16k-enhancement')\"")
    .add_local_dir(CLIPS_LOCAL, "/clips")
)

app = modal.App(APP_NAME)


def _frames(mp4):
    import subprocess
    import tempfile

    from PIL import Image

    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf", "fps=1", os.path.join(td, "f_%06d.jpg")], check=True)
        return [Image.open(os.path.join(td, f)).convert("RGB") for f in sorted(os.listdir(td)) if f.endswith(".jpg")]


def _vad_events(wav, vad_model, threshold=0.5):
    """Stream the clip through Silero VAD in 32 ms frames, as a live client would.
    Returns (kind, t) events, kind is 'start' or 'end'. 'end' fires after
    VAD_SILENCE_MS of silence, so its time already includes that wait."""
    import torch
    from silero_vad import VADIterator

    it = VADIterator(vad_model, threshold=threshold, sampling_rate=SR, min_silence_duration_ms=VAD_SILENCE_MS, speech_pad_ms=0)
    n = 512
    events = []
    for i in range(0, len(wav) - n + 1, n):
        ev = it(torch.from_numpy(wav[i:i + n]), return_seconds=False)
        t_now = (i + n) / SR
        if ev:
            if "start" in ev:
                events.append(("start", t_now))
            if "end" in ev:
                events.append(("end", t_now))
    it.reset_states()
    return events


@app.function(image=image, gpu=GPU, timeout=TIMEOUT_S, cpu=4, memory=32 * 1024)
def run(clip_ids: list, max_new_tokens: int = 120, vad_threshold: float = 0.5, denoise: bool = False, conc_ns: list = None,
        burst_ns: list = None, burst_rounds: int = 4) -> dict:
    import threading

    import numpy as np
    import soundfile as sf
    import torch
    from kokoro import KPipeline
    from silero_vad import load_silero_vad
    from transformers import (AutoModelForImageTextToText, AutoModelForSpeechSeq2Seq, AutoProcessor,
                              TextIteratorStreamer, pipeline)

    t_load = time.time()
    proc = AutoProcessor.from_pretrained(LLM_ID)
    llm = AutoModelForImageTextToText.from_pretrained(LLM_ID, dtype=torch.bfloat16, device_map="cuda").eval()
    asr_model = AutoModelForSpeechSeq2Seq.from_pretrained(ASR_ID, dtype=torch.float16).to("cuda")
    asr_proc = AutoProcessor.from_pretrained(ASR_ID)
    asr = pipeline("automatic-speech-recognition", model=asr_model, tokenizer=asr_proc.tokenizer,
                   feature_extractor=asr_proc.feature_extractor, device="cuda", chunk_length_s=30)
    tts = KPipeline(lang_code="a", device="cuda")
    vad = load_silero_vad()
    enhancer = None
    if denoise:
        # SepFormer trained on WHAM!, speech mixed with real cafe and bar noise, at 16 kHz
        from speechbrain.inference.separation import SepformerSeparation
        enhancer = SepformerSeparation.from_hparams("speechbrain/sepformer-wham16k-enhancement",
                                                    savedir="/tmp/sepformer", run_opts={"device": "cuda"})
    load_s = time.time() - t_load
    manifest = {c["id"]: c for c in json.load(open("/clips/manifest.json"))["clips"]}

    def sync():
        torch.cuda.synchronize()

    def transcribe(audio):
        sync()
        t = time.time()
        txt = asr({"raw": audio, "sampling_rate": SR}, generate_kwargs={"language": "en", "task": "transcribe"})["text"].strip()
        sync()
        return txt, time.time() - t

    def answer(history, system, frame):
        """Stream an answer. Returns full text, time to first token, time to first sentence, first sentence."""
        msgs = [{"role": "system", "content": [{"type": "text", "text": system}]}] + history[:-1]
        last = history[-1]
        msgs.append({"role": "user", "content": [{"type": "image", "image": frame}] + last["content"]})
        inputs = proc.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt").to("cuda")
        streamer = TextIteratorStreamer(proc.tokenizer, skip_prompt=True, skip_special_tokens=True)
        sync()
        t0 = time.time()
        th = threading.Thread(target=llm.generate, kwargs=dict(**inputs, streamer=streamer, max_new_tokens=max_new_tokens, do_sample=False))
        th.start()
        text, t_first, t_sent, first_sent = "", None, None, None
        for piece in streamer:
            if t_first is None and piece:
                t_first = time.time() - t0
            text += piece
            if t_sent is None:
                m = re.search(r"^(.+?[.!?])(\s|$)", text.strip(), re.S)
                if m or len(text.strip()) >= 60:
                    t_sent = time.time() - t0
                    first_sent = m.group(1) if m else text.strip()
        th.join()
        total = time.time() - t0
        if t_sent is None:
            t_sent, first_sent = total, text.strip()
        return text.strip(), t_first, t_sent, first_sent, total

    def speak_first(sentence):
        sync()
        t = time.time()
        gen = tts(sentence or "Okay.", voice="af_heart")
        _, _, audio = next(iter(gen))
        sync()
        return time.time() - t, len(audio) / 24000

    # warm-up so the first real turn isn't charged for CUDA init and kernel loading
    warm = np.zeros(SR * 2, dtype=np.float32)
    from PIL import Image as _I
    transcribe(warm)
    answer([{"role": "user", "content": [{"type": "text", "text": "Say hello."}]}], PROMPTS["default"], _I.new("RGB", (448, 448)))
    speak_first("Hello there.")

    if burst_ns:
        # True simultaneous load: N conversations, each on its own clip and camera frames, all
        # sending a turn at the same instant (a barrier), so all N requests are in flight together.
        # Each request is the turn's audio as the voice detector would cut it, then ASR, the LLM to
        # its first sentence, and TTS of that sentence. One process, one copy of each model, unbatched.
        ids = BURST_CLIPS
        data = {}
        for cid in ids:
            c = manifest[cid]
            w, _ = sf.read(os.path.join("/clips", c["wav"]), dtype="float32")
            data[cid] = (c, w, _frames(os.path.join("/clips", c["mp4"])))
        out = {}
        for n in burst_ns:
            rows, lock = [], threading.Lock()
            bar = threading.Barrier(n)

            def session(idx):
                cid = ids[idx % len(ids)]
                c, w, frames = data[cid]
                utts = c["utterances"]
                history = []
                for r in range(burst_rounds):
                    u = utts[r % len(utts)]
                    seg = w[int(max(0, u["start"] - 0.2) * SR):int((u["end"] + VAD_SILENCE_MS / 1000) * SR)]
                    frame = frames[min(int(u["end"]), len(frames) - 1)]
                    bar.wait()
                    t0 = time.time()
                    text, _ = transcribe(seg)
                    t1 = time.time()
                    history.append({"role": "user", "content": [{"type": "text", "text": text or "(silence)"}]})
                    ans, _, _, first, _ = answer(history, PROMPTS[c.get("prompt", "default")], frame)
                    t2 = time.time()
                    history.append({"role": "assistant", "content": [{"type": "text", "text": ans}]})
                    speak_first(first)
                    t3 = time.time()
                    with lock:
                        rows.append({"n": n, "session": idx, "clip": cid, "round": r, "t_start": t0, "t_asr_done": t1,
                                     "t_first_sentence": t2, "t_first_audio": t3, "proc_s": round(t3 - t0, 3),
                                     "asr_text": text, "first_sentence": first})
                    bar.wait()

            ths = [threading.Thread(target=session, args=(i,)) for i in range(n)]
            for th in ths:
                th.start()
            for th in ths:
                th.join()
            ev = sorted([(r["t_start"], 1) for r in rows] + [(r["t_first_audio"], -1) for r in rows], key=lambda x: (x[0], x[1]))
            cur = mx = 0
            for _, k in ev:
                cur += k
                mx = max(mx, cur)
            ps = sorted(r["proc_s"] for r in rows)
            summ = {"n": n, "requests": len(rows), "max_in_flight": mx, "p50_s": ps[len(ps) // 2],
                    "p90_s": ps[min(len(ps) - 1, int(0.9 * len(ps)))], "max_s": ps[-1]}
            out[str(n)] = {"summary": summ, "rows": rows}
            print("RESULT_BURST " + json.dumps(summ))
            print("RESULT_BURST_ROWS " + json.dumps(rows))
        return {"env": {"gpu": torch.cuda.get_device_name(0), "clips": ids, "rounds": burst_rounds}, "burst": out}

    if conc_ns:
        # Several conversations on one GPU: N threads share one copy of each model, unbatched,
        # each replaying clip_ids[0] on the clock with starts spread over one turn gap (11 s).
        # Each turn is handled when the voice detector ends it. Reply time is measured from the
        # clip spec's end of speech and corrected to the true end locally, as for the main run.
        clip = manifest[clip_ids[0]]
        wav, _ = sf.read(os.path.join("/clips", clip["wav"]), dtype="float32")
        frames = _frames(os.path.join("/clips", clip["mp4"]))
        ends = [t for k, t in _vad_events(wav, vad, vad_threshold) if k == "end"]
        utts = clip["utterances"]
        plan = []
        for i, u in enumerate(utts):
            nxt = utts[i + 1]["start"] if i + 1 < len(utts) else len(wav) / SR
            plan.append((u, next((t for t in ends if u["end"] - 0.2 <= t < nxt + 1.0), None)))
        conc = {}
        for n in conc_ns:
            rows, lock = [], threading.Lock()

            def session(idx, t_start):
                history, prev = [], 0.0
                for ti, (u, ep) in enumerate(plan):
                    if ep is None:
                        continue
                    while time.time() < t_start + ep:
                        time.sleep(0.002)
                    seg = wav[int(prev * SR):int(ep * SR)]
                    prev = ep
                    text, _ = transcribe(seg)
                    history.append({"role": "user", "content": [{"type": "text", "text": text or "(silence)"}]})
                    ans, _, _, first, _ = answer(history, PROMPTS[clip.get("prompt", "default")], frames[min(int(ep), len(frames) - 1)])
                    history.append({"role": "assistant", "content": [{"type": "text", "text": ans}]})
                    speak_first(first)
                    wall = time.time() - t_start - u["end"] + PLAYBACK_BUFFER_S
                    with lock:
                        rows.append({"session": idx, "turn": ti, "spec_end": u["end"], "wall_spec_s": round(wall, 3)})

            t0 = time.time() + 1.0
            ths = [threading.Thread(target=session, args=(i, t0 + i * 11.0 / n)) for i in range(n)]
            for th in ths:
                th.start()
            for th in ths:
                th.join()
            ws = sorted(r["wall_spec_s"] for r in rows)
            conc[str(n)] = rows
            print("RESULT_CONC " + json.dumps({"n": n, "rows": rows}))
            print(n, "sessions: wall p50", ws[len(ws) // 2], "max", ws[-1])
        return {"env": {"gpu": torch.cuda.get_device_name(0), "clip": clip["id"]}, "concurrency": conc}

    out = {"env": {"gpu": torch.cuda.get_device_name(0), "torch": torch.__version__, "llm": LLM_ID, "asr": ASR_ID,
                   "tts": "hexgrad/Kokoro-82M", "vad": "silero-vad 6.0.0", "vad_silence_ms": VAD_SILENCE_MS, "vad_threshold": vad_threshold, "load_s": round(load_s, 1)},
           "clips": {}}
    for cid in clip_ids:
        clip = manifest[cid]
        wav, sr = sf.read(os.path.join("/clips", clip["wav"]), dtype="float32")
        assert sr == SR, sr
        denoise_rtf = None
        if enhancer is not None:
            # enhance in 1 s blocks, as a live system would, and time it
            t_dn = time.time()
            blocks = []
            for b0 in range(0, len(wav), SR):
                blk = torch.from_numpy(wav[b0:b0 + SR]).unsqueeze(0).cuda()
                if blk.shape[1] < 400:
                    blocks.append(wav[b0:b0 + SR])
                    continue
                with torch.no_grad():
                    est = enhancer.separate_batch(blk)[0, :, 0].float().cpu().numpy()
                blocks.append(est[:blk.shape[1]])
            sync()
            wav = np.concatenate(blocks).astype(np.float32)
            denoise_rtf = round((time.time() - t_dn) / (len(wav) / SR), 3)
        frames = _frames(os.path.join("/clips", clip["mp4"]))
        events = _vad_events(wav, vad, vad_threshold)
        ends = [t for k, t in events if k == "end"]
        starts = [t for k, t in events if k == "start"]
        system = PROMPTS[clip.get("prompt", "default")]
        history, turns, prev_ep = [], [], 0.0
        utts = clip["utterances"]
        for i, u in enumerate(utts):
            nxt = utts[i + 1]["start"] if i + 1 < len(utts) else len(wav) / SR
            # end-of-turn: first VAD end event after the user's real end (minus a little slack), before the next turn
            ep = next((t for t in ends if t >= u["end"] - 0.2 and t < nxt + 1.0), None)
            early = [t for t in ends if u["start"] < t < u["end"] - 0.2]  # endpoints fired mid-sentence
            start_ev = next((t for t in starts if t >= u["start"] - 0.3), None)
            rec = {"tag": u["tag"], "utterance": u["text"], "start": u["start"], "end": u["end"],
                   "vad_start_delay_s": None if start_ev is None else round(start_ev - u["start"], 3),
                   "early_endpoints": len(early)}
            if ep is None:
                rec.update(missed=True)
                turns.append(rec)
                continue
            seg = wav[int(prev_ep * SR):int(ep * SR)]
            prev_ep = ep
            user_text, asr_s = transcribe(seg)
            frame = frames[min(int(ep), len(frames) - 1)]
            history.append({"role": "user", "content": [{"type": "text", "text": user_text or "(silence)"}]})
            text, ttft, t_sent, first_sent, llm_total = answer(history, system, frame)
            history.append({"role": "assistant", "content": [{"type": "text", "text": text}]})
            tts_s, first_audio_s = speak_first(first_sent)
            endpoint_s = ep - u["end"]
            rec.update(missed=False, endpoint_s=round(endpoint_s, 3), asr_text=user_text, asr_s=round(asr_s, 3),
                       llm_ttft_s=round(ttft or 0, 3), llm_first_sentence_s=round(t_sent, 3), llm_total_s=round(llm_total, 3),
                       tts_first_s=round(tts_s, 3), first_audio_len_s=round(first_audio_s, 2),
                       wall_s=round(endpoint_s + asr_s + t_sent + tts_s + PLAYBACK_BUFFER_S, 3),
                       answer=text, expect=u.get("expect", []), expect_none=u.get("expect_none", []))
            turns.append(rec)
            print(cid, u["tag"], rec["wall_s"], "|", user_text, "->", text[:90])
        out["clips"][cid] = {"prompt": clip.get("prompt", "default"), "group": clip["group"], "turns": turns,
                             "vad_events": events, "denoise_rtf": denoise_rtf, "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)}
    out["env"]["denoise"] = "speechbrain/sepformer-wham16k-enhancement, 1 s blocks" if denoise else None
    print("RESULT_JSON " + json.dumps(out, default=str, ensure_ascii=False))
    # plain JSON types only: the local client has no torch to unpickle with
    return json.loads(json.dumps(out, default=str))


tts_vol = modal.Volume.from_name("livex-cascade-tts", create_if_missing=True)


@app.function(image=image, cpu=4, memory=8 * 1024, timeout=20 * 60, volumes={"/tts": tts_vol})
def voice_answers(items: list) -> int:
    """Speak the cascade's logged answers in full with the same Kokoro voice, for the demo
    videos. The timed runs only synthesized each answer's first sentence."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    tts = KPipeline(lang_code="a", device="cpu")
    for it in items:
        parts = [a for _, _, a in tts(it["text"], voice="af_heart")]
        audio = np.concatenate([np.asarray(p, dtype=np.float32) for p in parts]) if parts else np.zeros(0, np.float32)
        sf.write(f"/tts/{it['key']}.wav", audio, 24000, subtype="PCM_16")
    tts_vol.commit()
    return len(items)


@app.local_entrypoint()
def voice(clips: str = "barge_1,q2_turns_2,q2_turns_1_snr0,v_swap,v_empty_hand,v_cats"):
    d = json.load(open(os.path.join(OUT_LOCAL, "all.json")))
    items = []
    for cid in clips.split(","):
        for i, t in enumerate(d["clips"][cid]["turns"]):
            if not t.get("missed"):
                items.append({"key": f"{cid}__{i}", "text": re.sub(r"[^\x00-\x7F]+", "", t["answer"]).strip() or "Okay."})
    print("voiced", voice_answers.remote(items))


@app.local_entrypoint()
def main(smoke: bool = False, noise_only: bool = False, vad_threshold: float = 0.5, denoise: bool = False, conc: str = "", burst: str = ""):
    if burst:
        res = run.remote([], burst_ns=[int(x) for x in burst.split(",")])
        os.makedirs(OUT_LOCAL, exist_ok=True)
        with open(os.path.join(OUT_LOCAL, "burst.json"), "w") as f:
            json.dump(res, f, indent=1, ensure_ascii=False)
        print("wrote burst")
        return
    if conc:
        res = run.remote(["q2_turns_1"], conc_ns=[int(x) for x in conc.split(",")])
        os.makedirs(OUT_LOCAL, exist_ok=True)
        with open(os.path.join(OUT_LOCAL, "concurrency.json"), "w") as f:
            json.dump(res, f, indent=1)
        print("wrote concurrency")
        return
    ids = ["q2_turns_1"] if smoke else [c for c in CLIPS if "snr" in c] if noise_only else CLIPS
    t = time.time()
    res = run.remote(ids, vad_threshold=vad_threshold, denoise=denoise)
    res["env"]["wall_clock_s"] = round(time.time() - t, 1)
    tag = "smoke" if smoke else "all" if not noise_only else f"noise_vad{int(vad_threshold * 100)}" + ("_denoised" if denoise else "")
    os.makedirs(OUT_LOCAL, exist_ok=True)
    with open(os.path.join(OUT_LOCAL, f"{tag}.json"), "w") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    print("wrote", os.path.join(OUT_LOCAL, f"{tag}.json"), "in", res["env"]["wall_clock_s"], "s")
