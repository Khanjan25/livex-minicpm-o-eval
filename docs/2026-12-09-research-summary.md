# MiniCPM-o 4.5 for LiveX avatars: research summary

Draft, 2026-12-09. Read from primary sources only. Every claim cites its source; anything not read directly is marked **(guess)** or **(estimate)**. Source keys are listed at the end.

## TL;DR

MiniCPM-o 4.5 is a 9B open-weights model (Apache-2.0) that sees, listens and speaks at the same time. For an avatar that must see the user, it is the most complete open option we found. But five things in the sources make it risky as LiveX's production core, and the test plan is built to confirm or refute each:

1. **It decides once per second.** Inputs and outputs move in 1 s chunks [TR §3.3], so turn-taking can't be finer than ~1 s. LiveX's AI Engineer posting targets sub-200 ms end-to-end latency [JD].
2. **Real time is tight.** The official demo needs ~0.9 s of compute per 1 s chunk on an A100, ~0.5 s with torch.compile [DEMO]. Slower GPUs may fall behind.
3. **Sessions are short.** The team recommends ≤ 8K multimodal tokens [I-1131]. At ~75–100 tokens/s **(estimate)**, that is ~1.5–2 minutes. A user reports garbage output and disconnects after ~100 s [D-49]. The sliding window that could fix this is off by default [CODE].
4. **No mid-session text or tools.** Full-duplex mode was not trained on text input [I-1085] or tool calls [D-21]. An enterprise avatar can't look anything up mid-conversation.
5. **One GPU per conversation.** One duplex session owns a worker (one GPU) until it ends [D-29, DEMO].

The strengths are real too: strong published vision scores, native voice cloning, an open license, and a working official demo stack.

## 1. What the model is

- **Size and parts.** 9.37B parameters in BF16 [HF-API]. SigLIP ViT (0.4B) for vision, Whisper-medium encoder (0.3B) for audio, Qwen3-8B as the LLM, and a ~0.3B Llama-style speech-token decoder plus a streaming flow-matching vocoder [TR §2, App. A]. The model card describes the same stack as "SigLip2, Whisper-medium, CosyVoice2, Qwen3-8B" [MC].
- **End to end.** The parts are connected through hidden states and trained jointly, not chained as text [TR §2].
- **Vision tokens.** In full-duplex mode each frame is capped at 448×448 and compressed to 64 tokens; the offline cap is 2240×2240 [TR §2].
- **Audio tokens.** 50 Whisper features/s, compressed 5× to 10 tokens/s [TR §2].
- **Speech output.** The LLM emits only text tokens (3–4/s at speaking rate). A small decoder turns LLM hidden states into 25 speech tokens/s, and the vocoder turns those into 24 kHz audio [TR §2, App. A; MC code `output_sample_rate=24000`].
- **Context.** Max context is 40,960 tokens [TR App. A], but the team recommends ≤ 8K multimodal tokens and says > 12K is out of range [I-1131].
- **Modes.** Full-duplex omni (video+audio in), full-duplex audio, and classic turn-based (half-duplex) chat, switchable at runtime [TR §1; DEMO].
- **Released** 2026-02-03; current weights revision `fb09628e…`, last modified 2026-11-09 [HF-API].

## 2. How full-duplex works (Omni-Flow)

- Time is cut into windows of length t. In each window the model first reads the new video frame(s) and audio, then writes output. If it shouldn't speak, it writes a `[listen]` token [TR §3.1–3.2].
- **Chunk size is 1.0 s.** The ablation tried 1.0, 0.2 and 0.1 s. Smaller chunks badly hurt quality (e.g. MMLU 0.65 → 0.45 → 0.32), so they chose 1.0 s [TR §3.3, Table 1]. This is the root of the ~1 s turn-taking granularity.
- **Speak or listen is a separate decision.** The model first predicts a binary listen/speak token, then content (the "LS" setup beats merging both into one prediction) [TR §3.3].
- **No external VAD.** Because the model decides every window whether to talk, it "reduces the reliance on external VAD" [TR §3.2].
- **TAIL (time-aligned interleaving).** The model controls how much text it writes per chunk so the speech heard stays aligned with the present, not with text written seconds earlier. Speech for the last few text tokens is deferred one chunk for pronunciation look-ahead [TR §3.4]. The cost is slightly worse English WER: 3.93 for TAIL vs 2.38 for fixed interleaving on SeedTTS-EN [TR Table 10].
- **Runtime API.** `model.as_duplex()`, `prepare(system prompt, ref_audio)`, then per chunk `streaming_prefill(audio_waveform, frame_list)` and `streaming_generate(...)`. Each call returns `is_listen`, `text`, `audio_waveform`, `end_of_turn` and `current_time` [MC]. This lets us replay recorded videos chunk by chunk and log every decision, which is the core of our test harness.
- **Knobs in the demo code:** `listen_prob_scale`, `force_listen_count`, `temperature` 0.7, `tts_temperature` 0.8, `max_new_speak_tokens_per_chunk` (20 in the model-card example), and sliding-window modes `off` / `basic` / `context` (default `off`) [CODE].

## 3. How proactive mode works

- The LLM watches the video and audio and decides at 1 Hz whether to speak, with no user request needed [MC; TR §3.1].
- The proactive skills (continuous scene description, reminders) come from a small set of hand-built, annotated full-duplex scenarios [TR §4.3].
- The authors call proactive behaviour "still relatively simple" [TR §8].
- **No benchmark measures it.** The only full-duplex result is vision-only commentary (see §4). **For an avatar, the cost of a false trigger (talking over someone, or talking to nobody) is unmeasured.**

## 4. Published numbers and how they were measured

| Claim | Number | How measured | Source |
|---|---|---|---|
| Vision-language overall | OpenCompass 77.6 (instruct), 78.2 (thinking); Gemini 2.5 Flash 78.5 | 8-benchmark average, offline image QA | TR Tables 2–3 |
| Hallucination | HallusionBench 63.2; MMHal hall-rate 24.3% (Gemini 2.5 Flash 23.9%) | offline image QA | TR Table 2 |
| Video | Video-MME (no subs) 70.4 vs Gemini 2.5 Flash 75.6 | offline video QA | TR Table 2 |
| English ASR | LibriSpeech clean/other WER 1.4 / 2.8 | offline | TR Table 4 |
| Spoken QA | VoiceBench AlpacaEval 4.81/5; Speech TriviaQA 75.5 | offline | TR Table 4 |
| English TTS | SeedTTS-EN WER 2.38, SIM-o 64.9; LongTTS-EN WER 3.37 (CosyVoice2 14.80) | offline TTS, fixed interleaving | TR Table 5 |
| TTS in duplex mode (TAIL) | SeedTTS-EN WER 3.93 | offline TTS | TR Table 10 |
| Omni (audio+video) understanding | Daily-Omni 80.2, WorldSense 55.7, Video-MME-short w/ audio 84.7 | **simplex** (turn-based), not streaming | TR Table 7 |
| Full-duplex | LiveSports-3K-CC win rate 54.4 vs StreamingVLM 45.6 | **vision-only, no audio**; live sports commentary | TR §6.5, Table 8 |
| Throughput (vLLM, RTX 4090) | BF16 154.3 tok/s, 19 GB; INT4 212.3 tok/s, 11 GB | **text-only** throughput; first-token latency 0.59 s with 64-frame input | TR Table 11 |
| Real-time factor | PyTorch BF16: OOM on 4090, 2.43 on DGX Spark; PyTorch INT4: 1.26 (4090); llama.cpp-omni FP16 0.27, INT4 0.21 (4090) | RTF of the streaming pipeline; workload not fully specified | TR Table 12 |
| Demo per-unit latency (A100) | ~0.9 s per 1 s unit; ~0.5 s with torch.compile; VRAM ~21.5 GB/worker | official demo, omni full-duplex | DEMO |

**Gaps that matter to LiveX:**

- **No audio+video full-duplex benchmark.** The authors say none exists and show qualitative demos instead [TR §6.1].
- **No response-latency number.** Nobody reports time from end of user speech to first audio, nor barge-in stop time. RTF only says whether compute keeps up, not how long the user waits.
- **Contradictory PyTorch numbers.** PyTorch RTF > 1 on both tested devices [TR Table 12] seems to clash with the A100 demo's ~0.9 s/unit [DEMO]. Different GPUs and settings **(guess)**. We have to measure on our own hardware.
- **Mostly offline, Chinese-heavy evaluation.** Many benchmarks are offline or Chinese (AISHELL, WenetSpeech, CMMLU, SeedTTS-ZH).

## 5. Known limitations (sources + open GitHub issues)

From the authors [TR §8; DOC Limitations]:

- **Fragile in long streams.** Robustness in long, dynamic real-world streaming "still require[s] further improvement".
- **Unstable streaming speech.** Speech in omni streaming mode is "occasionally" unstable: mispronunciation, and **mixing English and Chinese**.
- **Simple proactive behaviour.**
- **High latency on the hosted demo** over overseas links; they recommend local deployment.

From GitHub (read 2026-12-09; the repos now redirect to `OpenBMB/MiniCPM-V` and `OpenBMB/MiniCPM-o-Demo`):

- **Long context breaks.** [I-1131] Greedy decoding returns empty or looping output once multimodal input passes ~12K tokens (on an L40S). The maintainer confirms the model was trained and validated for ≤ 8K and that > 12K is out of range.
- **~100 s sessions.** [D-49] At 5–10 fps the model starts answering nonsense after a few sentences (1 fps is fine), and sessions drop after ~100 s with an 8192 KV size. No maintainer reply.
- **Missed turns.** [D-28] In full-duplex the model often fails to respond when the user stops talking, until the user repeats that they're done. Maintainer only pointed to the realtime API.
- **Choppy audio.** [D-30] Full-duplex audio stutters every 2–3 s on an L20 GPU (half-duplex is smooth). The reporter later tied it to the client device; maintainer suggested updating.
- **One user per GPU.** [D-29] Each full-duplex session holds one worker exclusively, vLLM and similar frameworks don't support duplex yet, and "concurrency is quite limited".
- **No text input in duplex.** [I-1085] Full-duplex was not trained with text input after the initial prompt.
- **No tool calling in duplex.** [D-21] Tool calling exists in text mode only. Separately, the demo's protocol silently drops `tools` fields; a fix PR (#63) is open.
- **TTS truncation bug.** [I-1141] An empty-TTS-span bug when speech is truncated (title only read).
- **Language coverage.** Russian is not supported in native full-duplex [I-1147, title only].
- **Setup friction.**
  - Model card pins `transformers==4.51.0` and Python 3.10, saying other versions "may have compatibility issues (under investigation)" [MC].
  - The official worker Docker image uses Python 3.12 + torch 2.8.0/cu128 [DEMO Dockerfile].
  - `minicpmo-utils` pins `librosa==0.9.0` [PyPI], but the demo's requirements warn that librosa 0.9.x crashes on new setuptools (missing `pkg_resources`) and require ≥ 0.10.2 [DEMO requirements.txt].
  - torch.compile adds ~5 min warm or ~15 min cold start [DEMO].

## 6. License

- **Apache-2.0** for code and weights [LIC; MC metadata; HF-API tag `license:apache-2.0`]. Registration is an optional questionnaire, not a condition [LIC].
- Upstream parts:
  - Qwen3-8B: Apache-2.0.
  - Whisper: MIT.
  - CosyVoice2: Apache-2.0.
  - SigLIP2: Apache-2.0.

  **(From memory, not re-read today; verify before the report.)**
- The authors disclaim liability for outputs [LIC].
- **Practical risk:** the voice-cloning examples imitate real public figures [DOC]. LiveX would need consent rules for any cloned avatar voice (product and legal question, not a license blocker).

## 7. What matters for a real-time avatar that has to see the user

Ranked by how much it decides the recommendation **(my judgment)**:

1. **Response latency and turn-taking.** Time from user stops to avatar audio starts, missed turns, talking over the user, and stopping when interrupted. Humans leave gaps of roughly 200 ms between turns (Stivers et al., PNAS 2009; **from memory, verify**). The 1 s chunk sets a floor. Lip-sync and rendering add more latency downstream.
2. **Keeping real time.** Compute per 1 s chunk must stay under 1 s, at p95 and in the worst case, on the GPU LiveX would buy. One miss means audio gaps.
3. **Seeing the user.** Gestures, held-up objects, expressions, a second person arriving. And **visual staleness**: how many seconds until the answer reflects a change. The duplex mode uses 448 px and 64 tokens per frame [TR §2], far less detail than the offline benchmark settings.
4. **English speech quality.** WER, Chinese code-mixing rate, a stable persona voice across a session, and voice cloning from a short reference.
5. **Session length.** The 8K-token limit vs kiosk sessions of 2–10 minutes; whether the sliding-window modes fix it without forgetting.
6. **Robustness.** Airport or stadium noise, background speech, several people in frame. All of these matter for LiveX's deployments [JD-SE].
7. **Cost and scale.** GPU-hours per concurrent conversation, given one session per GPU.
8. **Integration.**
   - Output is text plus 24 kHz audio, so LiveX's own audio-driven face animation can consume it directly.
   - There's no text or tool channel mid-session, so business logic (FAQs, bookings, RAG) needs a workaround: system prompt only, or a hybrid with turn-based mode.
   - Echo: the avatar's own voice must not leak back into the mic stream **(guess: needs AEC at the kiosk; not covered by the sources)**.
9. **Alternatives worth a sentence in the report:**
   - Qwen3-Omni-30B-A3B, the paper's main baseline [TR].
   - DuplexOmni (arXiv 2606.09186): built on Qwen3-Omni, reports 0.506 s response latency on Full-DuplexBench with 480 ms slices. Weights "will be released" [DUPLEXOMNI, via fetched summary, not read in full].
   - A cascaded ASR → LLM → TTS pipeline with a separate vision model.

## Sources

- **[TR]** MiniCPM-o 4.5 technical report, https://arxiv.org/html/2604.27393 (read in full 12/9; also `docs/MiniCPM_o_45_technical_report.pdf` in the main repo)
- **[MC]** Model card, https://huggingface.co/openbmb/MiniCPM-o-4_5 (README read via raw file; truncated after the half-duplex section, the remainder read from [DOC])
- **[HF-API]** https://huggingface.co/api/models/openbmb/MiniCPM-o-4_5 (sha, size, license tag, created date)
- **[DOC]** https://github.com/OpenBMB/MiniCPM-o/blob/main/docs/minicpm_o4dot5_en.md (repo commit c338612, 2026-11-27)
- **[LIC]** https://github.com/OpenBMB/MiniCPM-o/blob/main/docs/project_en.md#model-license and repo `LICENSE` (Apache-2.0)
- **[DEMO]** https://github.com/OpenBMB/minicpm-o-4_5-pytorch-simple-demo (now `OpenBMB/MiniCPM-o-Demo`; README, `requirements.txt`, `docker/Dockerfile.worker-backend`, `benchmark.py`, `gateway.py`; commit 2026-09-15)
- **[CODE]** Same repo, `MiniCPMO45/modeling_minicpmo_unified.py` (lines ~170–230, 4337–4370) and `MiniCPMO45/utils.py` (`DuplexWindowConfig`)
- **[WEBRTC]** https://github.com/OpenSQZ/MiniCPM-V-CookBook/blob/main/demo/web_demo/WebRTC_Demo/README.md (LiveKit-based; duplex needs ≥ 12 GB VRAM with Q4_K_M; ports 3000/8025/7880/9060)
- **[LCPP]** https://github.com/OpenSQZ/MiniCPM-V-CookBook/blob/main/deployment/llama.cpp-omni/minicpmo_4_5_llamacpp_omni.md (`llama-omni-test-duplex`, `llama-omni-server`; Q4_K_M ~9 GB, Q8_0 ~13 GB, F16 ~20 GB)
- **[I-1131]** https://github.com/OpenBMB/MiniCPM-V/issues/1131
- **[I-1085]** https://github.com/OpenBMB/MiniCPM-V/issues/1085
- **[I-1141]** https://github.com/OpenBMB/MiniCPM-V/issues/1141 (title only)
- **[I-1147]** https://github.com/OpenBMB/MiniCPM-V/issues/1147 (title only)
- **[D-21]** https://github.com/OpenBMB/MiniCPM-o-Demo/issues/21
- **[D-28]** https://github.com/OpenBMB/MiniCPM-o-Demo/issues/28
- **[D-29]** https://github.com/OpenBMB/MiniCPM-o-Demo/issues/29
- **[D-30]** https://github.com/OpenBMB/MiniCPM-o-Demo/issues/30
- **[D-49]** https://github.com/OpenBMB/MiniCPM-o-Demo/issues/49
- **[PyPI]** https://pypi.org/pypi/minicpmo-utils/json (v1.0.7 latest; requires `librosa==0.9.0`, `transformers>=4.51,<4.53`)
- **[JD]** LiveX AI Engineer posting, https://jobs.ashbyhq.com/livex/3c93ff4b-8a71-4b8c-91cf-46e47339c9a7 ("sub-200ms end-to-end latency")
- **[JD-SE]** LiveX Solution Engineer posting (deployments at airports, stadiums, conferences)
- **[DUPLEXOMNI]** https://huggingface.co/papers/2606.09186
