# Lean run

The lean plan from `test-plan.md`, cut down to fit Modal's free credit and to run unattended.

## What changed from the plan

- No webcam clips were recorded, so the clips are synthetic. Each one is a rendered still with a synthetic English voice, built on Modal from `data/clip-specs.json`. Exact utterance times are known, so no VAD is needed.
- Dropped for budget: multiple sessions per GPU, the INT4 llama.cpp build, the live demo and the voice-cloning test.
- Speaker-similarity scoring is dropped. Whisper transcripts are kept.

## Cost controls

- One orchestrator function runs on Modal, so nothing depends on a laptop staying awake.
- Before each paid step it takes the higher of Modal's metered cost for the cycle and its own estimate, adds the step's worst case, and skips the step if the total would pass $25.
- The smoke test has to pass before the suite runs. Paid steps are never retried.
- Every function has a timeout and containers scale to zero.
- After the run, results are copied down and both volumes are deleted.

## Metric definitions

Chunk k holds input seconds k to k+1.

- **Replay latency** is (k+1) minus the end of the user's speech, where k is the first chunk at or after the end of speech where the model speaks. It doesn't depend on the GPU.
- **End of speech** is measured from the clip's waveform, the last 20 ms frame above -40 dB, not taken from the clip spec. The spec times included 0.43 to 0.65 s of trailing silence from the TTS voice, which made every reply look faster than it was.
- **Wall-clock latency** is replay latency plus the measured compute for chunk k plus a 0.2 s playback buffer.
- **Missed turn** means the model never spoke before the next utterance. **Late** means replay latency over 3 s.
- **Talk-over** means model audio was playing for more than 0.3 s while the user was speaking. Model audio plays in order, so each chunk's audio waits for audio already queued.
- **Barge-in decision time** is the time from the start of the interruption until the model's first LISTEN chunk ends. **Audio tail** is how much queued audio would keep playing after the interruption if the client didn't flush it.
- **Correct** means the reply text contains one of the expected keywords. **Hallucinated** means it contains a forbidden one.
- **Proactive false starts** count the times the model started speaking during windows where it should have stayed quiet, per minute.
- **WER** compares Whisper large-v3's transcript of each model turn with the model's own text.
- **CJK** flags any Chinese, Japanese or Korean characters.

## Added after the first scoring pass

- **Clean turns** are the turns where no model audio was playing as the user finished. Reply latency is reported for all turns and for clean turns, so an old answer still running can't pass as a fast reply.
- **No answer** means the model never spoke, or spoke with no text behind it. The long session with the window off had four of these, which the first scoring counted as answered.
- Forbidden words for the hallucination check now match whole words only. The squashed match had flagged "pen" inside "open".
- Speed is also pooled per batch, every chunk after the first across all runs, and the report quotes those numbers.

## Cascade baseline and concurrency

- `modal/cascade-baseline.py` runs Silero VAD, Whisper large-v3-turbo, Qwen3-VL-8B and Kokoro-82M on the same clips on one A100. Latency per turn is the VAD end-of-turn time minus the true end of speech, plus Whisper time, plus time to Qwen3-VL's first sentence, plus time to Kokoro's first audio, plus the same 0.2 s buffer.
- `modal/concurrency.py` runs one, two and three MiniCPM-o sessions on one GPU, each in its own process, fed in real time. Late is how long after a chunk arrived its compute finished.
- `eval/compare.py` scores both into `results/tables/compare.md`.
