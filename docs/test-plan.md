# Test plan: MiniCPM-o 4.5 for LiveX real-time avatars

The plan as written on 2026-12-09, before any GPU run. The run that actually happened was a cut-down version of it, described with what changed in [lean-run.md](lean-run.md).

Background and sources: [research-summary.md](research-summary.md). **(guess)** and **(estimate)** mark anything not read from a source.

## The one question

Should LiveX build its "avatar that sees you" on MiniCPM-o 4.5? If yes, on what hardware and with what workarounds? If no, what blocks it?

The paper never measured what an avatar user feels: time to a reply, talking over people, missed turns, how fast vision updates, English speech, session length and cost per conversation. So we measure exactly those, on our own GPUs, with repeatable inputs.

## Method in one paragraph

The official duplex API takes one 1 s chunk at a time and returns, per chunk, whether the model listened or spoke, its text, its audio and timing [MC]. So we **replay recorded webcam videos chunk by chunk** and log everything. The same clip gives the same input every time, decisions don't depend on GPU speed, and we can run the suite on the cheapest GPU that fits.

GPU speed is measured separately (Q1), and the two combine into a wall-clock latency estimate. A short **live session** through the official demo, on Modal, checks that the replay numbers match what a person feels, and gives us a screen recording for the report.

## Questions, metrics and inputs

| # | Question | Metric | Method | Inputs | Proposed bar **(my judgment, approve or change)** |
|---|---|---|---|---|---|
| Q1 | Does it keep real time, and on which GPU? | Compute time per 1 s chunk: p50, p95, max; % of chunks over 1.0 s (deadline misses); split into LISTEN vs SPEAK chunks; peak VRAM; load time | Official `benchmark.py` from the demo repo (per-module timing, LISTEN/SPEAK split) plus our own timer in the replay loop. Configs: BF16 eager, BF16 + `torch.compile`, INT4 via `llama-omni-test-duplex` | Same 5 clips (~5 min total) on L40S, A100-80GB and H100 | p95 < 0.85 s/chunk with no misses on the GPU we recommend |
| Q2 | How long does the user wait, and does turn-taking work? | **Response latency (RL)** = first reply audio − end of user speech; missed-turn rate (no reply within 3 s); talk-over rate (model speaks while user speaks); **barge-in stop time** (user starts talking during a reply until the model goes LISTEN) | Replay. End of speech from Silero VAD on the input audio (the demo ships a VAD module). Wall-clock RL = (k+1)·1 s + compute(k) + 0.2 s playback buffer − t_end, where k is the first SPEAK chunk. Cross-check 10 turns in the live demo from the screen recording | 12 Q&A clips (~40 turns); 6 interruption clips | Median RL ≤ 1.5 s; missed turns < 5%; barge-in stop ≤ 2 s |
| Q3 | Does it actually see the user? | Accuracy on visual probes (correct / partial / wrong, rubric labelled by me); **visual staleness** = seconds from a scene change until a correct answer; hallucination rate on "what's in my hand?" when nothing is | Replay; questions spoken in the clip | 15 clips: 5 held objects; finger count; text on a card; shirt colour; silent wave; thumbs up; smile vs frown; second person enters; object swapped mid-clip; empty-hand control | ≥ 80% correct; staleness ≤ 2 s; no hallucinated objects |
| Q4 | Does proactive mode help or hurt? | False triggers per minute (speaks when it shouldn't); hit rate on events where speaking is right | Replay with two system prompts: default assistant, and a kiosk greeter prompt | 6 × 60 s clips: person sits silently; person on a phone call; background TV/babble with nobody in frame; empty scene; person walks up and waves; person holds a "Help?" sign | < 1 false trigger per 5 min; greets on wave/sign |
| Q5 | Is the English speech good enough? | Intelligibility WER: Whisper-large-v3 transcript of the model's audio vs its own text stream; **Chinese leakage**: % of turns with CJK characters in text or Chinese detected in audio; voice consistency: speaker-embedding cosine (ECAPA) vs reference, per turn and over time; MOS-lite (me, 1–5, 20 samples) | Reuse Q2–Q4 outputs (no extra GPU) + a voice-cloning test with one custom reference voice | All replay outputs; 1 reference voice clip (~10 s, consented) | WER ≤ 5%; zero Chinese leakage in English sessions; stable voice |
| Q6 | How long can a session last? | RL, missed turns and garbage rate (empty, looping or CJK output) per minute; KV length; VRAM; recall of an early fact at the end | Replay 10 min sessions with sliding window `off`, `basic` and `context` | 2 × 10 min scripted sessions (a question about every 45 s, recall question at the end) | No degradation over 5 min in at least one window mode |
| Q7 | Cost and concurrency? | Sessions per GPU at RTF < 1; $ per conversation-hour | Several workers per GPU (the demo ships `docker-compose.multi.yml`; we copy its process layout) on H100 80 GB, 1 to 3 workers (~21.5 GB each [DEMO]) | Q1 clips run in parallel | Report as is; compare with 1 session/GPU |
| Q8 | Does it fit LiveX's stack? | Checklist: output format and timing for lip-sync; system-prompt and voice control; any mid-session text, tool or RAG path; echo-cancellation needs; licensing | Code and doc reading, plus one experiment: a kiosk FAQ in the system prompt, then questions on it at 1 min and 4 min | 1 clip pair | Qualitative |
| Q9 | Noise robustness (airport, stadium) | Q2 and Q4 metrics again at babble-noise SNR 10 dB and 0 dB | ffmpeg mixes babble into the Q2 and Q4 clips | Derived from existing clips (no new recording) | Missed turns < 10% at 10 dB |

**Repeats.** Decoding samples (`decode_mode="sampling"` [MC]), so every behaviour clip runs **2 seeds**. We report the spread, not one lucky run.

**Out of scope** (say so in the report): fine-tuning; multilingual; a full benchmark re-run of the paper's tables; building our own avatar renderer. A cascaded ASR+LLM+TTS baseline is optional (see open questions).

## Test inputs

- **Main set: ~40 short clips I record** on a laptop webcam and mic, from a scripted shot list (to be added to `data/`). Real face, real voice, real room. Total footage ~35 min.
  - Consent is his own.
  - Clips stay out of the public repo unless he chooses otherwise; the repo keeps the manifest and labels.
- **Sanity set.** The official clips in the model repo (`assets/omni_duplex1.mp4`, `omni_duplex2.mp4`) and the demo repo (`assets/samples/compile.mp4`), so our numbers can be compared with theirs.
- **Derived.** Noise-mixed copies for Q9, and frame-rate variants for the 1 / 5 fps check from issue D-49.

## Hardware on Modal

Prices read from https://modal.com/pricing on 2026-12-09. GPU per hour: L40S $1.99, A100-80GB $2.69, H100 $4.29, L4 $0.74. On top: CPU $0.0473/core/h, RAM $0.008/GiB/h, Volumes free up to 1 TiB.

- **L40S 48 GB (default).** All replay-based behaviour tests (Q2–Q6, Q9). They don't need real-time speed, and the 21.5 GB footprint fits [DEMO].
  - Caveat: L40S has much less memory bandwidth than an A100 **(from memory, verify)**, and the A100 already needs ~0.9 s per 1 s chunk without compile [DEMO]. So **the L40S may not keep real time**. That's a finding, not a blocker.
- **A100-80GB.** Q1 middle point, and the GPU the demo team quotes.
- **H100.** Final latency check (Q1), concurrency (Q7), and the live demo.
- **INT4 / llama.cpp-omni.** On L40S (works on any ≥ 12 GB GPU [WEBRTC]).
- **No Docker on Modal.** The official stack is Docker Compose. On Modal we run its three processes (gateway, worker, backend) directly in one container, following its Dockerfile and entrypoint **(guess: needs a few hours to get right)**.

## GPU hours and cost (estimate)

Assumes 4 CPU cores + 32 GiB RAM per GPU container (~$0.45/h overhead).

| Block | GPU | Hours | Cost |
|---|---|---|---|
| Image build + weight download (~21 GB to a Volume) | CPU only | 0.3 | ~$0.10 |
| Smoke test | L40S | 0.5 | $1.00 |
| Harness debugging | L40S | 2.0 | $3.98 |
| Behaviour suite Q2–Q5, Q9 (~70 min footage × 2 seeds + reloads) | L40S | 3.0 | $5.97 |
| Long sessions Q6 (3 modes × 10 min + overhead) | L40S | 1.5 | $2.99 |
| Q1 speed: L40S / A100-80 / H100 (compile cold start ~15 min) | mixed | 0.5 / 0.75 / 1.0 | $7.30 |
| Q1 INT4 llama.cpp-omni (build + run) | L40S | 1.5 | $2.99 |
| Q7 concurrency | H100 | 1.0 | $4.29 |
| Live demo session + recording | H100 | 1.5 | $6.44 |
| **GPU subtotal** | | **13.25 h** | **$34.95** |
| CPU/RAM overhead (13.25 h × $0.45) | | | $5.96 |
| Contingency +25% | | | $10.23 |
| **Full plan total** | | | **≈ $51** |

**Lean plan (fits the $30 free credit): ≈ $24.**

- Drop Q7 and INT4.
- Cut debugging and the behaviour suite to 2 h and 2.5 h.
- Q1 only on L40S + H100 (0.75 h).
- Live demo on whichever GPU passes Q1, 1 h.

**What the lean plan loses:** the cost-per-conversation number (Q7), and the edge/INT4 option LiveX might want for kiosks.

Cost controls built into the code:
- Every function has a `timeout`.
- Containers scale to zero.
- Weights download once to a Volume (no re-download per run).
- Runs are logged with GPU type and wall time, so actual spend can be reconciled against this table.

## Proposed repo structure

```
README.md                         index + how to reproduce
docs/   YYYY-MM-DD-research-summary.md, -test-plan.md
modal/  YYYY-MM-DD-lean-run.py            image, clip build, replay, budget guard
        YYYY-MM-DD-duplex-replay.py       replay harness: clip -> per-chunk JSONL (Q1-Q6, Q9)
        YYYY-MM-DD-live-demo.py           official demo processes + Modal tunnel (live session)
        YYYY-MM-DD-llamacpp-int4.py       llama.cpp-omni build + duplex test (Q1 INT4)
eval/   YYYY-MM-DD-metrics.py             RL, missed turns, talk-over, barge-in, false triggers
        YYYY-MM-DD-speech-metrics.py      Whisper WER, CJK leakage, speaker similarity
        YYYY-MM-DD-labels.csv             vision probe labels + rubric
data/   YYYY-MM-DD-shot-list.md           what to record, scripted lines, expected behaviour
        manifest.csv                      clip ids, durations, event timestamps (no raw video in git)
results/ <run-id>/chunks.jsonl, summary.json   one folder per run; GPU, commit, seed recorded
report/ YYYY-MM-DD-report.md (+ PDF export)
```

## Proposed report outline (aim: 6–8 pages + appendix)

1. **Recommendation in one paragraph.** Yes / no / "yes for X, not for Y", with the 3 numbers that decide it.
2. **What LiveX needs.** Requirements for a seeing avatar (latency, turn-taking, vision, voice, session length, cost, integration).
3. **The model in one page.** Omni-Flow, the 1 s chunk, TAIL, proactive mode, and what the paper did and didn't measure.
4. **Method.** Replay harness, test clips, hardware, metrics, and how the live session cross-checks replay.
5. **Results, one section per question (Q1–Q9).** A chart or table each, plus 1–2 short video examples (via the official `generate_duplex_video` utility [MC]).
6. **Failure gallery.** The worst cases, with clips.
7. **Cost per conversation-hour and deployment options.** BF16 vs INT4, GPU choice.
8. **Risks and workarounds.** Session length, tools/RAG, code-mixing, echo cancellation, maturity.
9. **Alternatives and what I'd do next** (with LiveX's data and GPUs).

Appendix: setup notes, exact versions, raw tables, how to reproduce. Plus one line on the tools used (AI assistance).

## Schedule (4 working days, submit Sun 12/13 evening ET; hard deadline Mon 12/14 12:39 AM ET)

| Day | Me | Code and automation (GPU only after approval) | Exit check |
|---|---|---|---|
| Wed 12/9 (today) | Review the plan; decide the open questions; approve a budget | Done: research, plan, Modal draft | Plan approved |
| Thu 12/10 | Record the ~40 clips from the shot list (~1.5 h); run `modal run` for download + smoke test (~1 h) | Shot list; replay harness; metrics code; fix setup breakage | Smoke test passes; 3 clips replay end to end |
| Fri 12/11 | Label vision probes; spot-check outputs | Q1 on L40S; full behaviour suite Q2–Q5, Q9; Q6 long sessions | All JSONL results in `results/` |
| Sat 12/12 | Live session (~45 min) + screen recording; MOS-lite ratings | Q1 on A100/H100; Q7; INT4; metrics and charts | All tables and charts drafted |
| Sun 12/13 | Read the draft, edit in his own words, decide the recommendation; make repo shareable; submit by evening | Report draft by noon; repo clean-up; README | Submitted |

**Biggest schedule risk: setup** (the pinned `transformers==4.51.0`, librosa/setuptools conflict, demo processes outside Docker). The Thu smoke test exists to surface it early.

**Fallback if the live demo won't run on Modal by Sat noon:** use replay-generated demo videos only. They're reproducible and they show the same behaviour. Say so in the report.
