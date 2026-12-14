# Evaluating MiniCPM-o 4.5 for LiveX real-time avatars

LiveX wants avatars that see the person they're talking to. MiniCPM-o 4.5 is an open 9B model that hears, sees and talks at the same time. I ran it on Modal GPUs against 26 synthetic clips, and ran a cascaded pipeline on the same clips for comparison, measuring what an avatar user would feel. That means how long they wait, whether it talks over them, whether it sees what they hold up, and how long a session lasts.

I would not use MiniCPM-o 4.5 as the core of the avatar today. It saw well, getting all 16 scored vision answers right, but on an A100 a user waits a median 2.14 seconds from the end of their question to the start of its reply, timed end to end. A plain cascade of a voice detector (Silero VAD, which hears when the user starts and stops talking), Whisper (speech to text), Qwen3-VL-8B (the language model that sees the camera frame and writes the reply) and Kokoro (text to speech), run on the same A100 and the same clips, replied in 1.15 seconds with every scored answer right, though it refused 3 of 36 fair requests. Out of the box MiniCPM-o also greets most users in Chinese until it's given an English reference voice, keeps talking through interruptions, and breaks down from minute 2.5 with default settings. Its real advantages are crowd noise, where the cascade never answered, and speaking first, though a cascade could add speaking first with a person detector on the camera. Building on the cascade would be more practical, with the ability to switch easily to MiniCPM later if there is a future improvement to that lineup. The clips are synthetic voices over still images and each ran once or twice, so treat this as a first pass.

Start with the short report, [report/short-report.md](report/short-report.md), about a 6 minute read. The full report with every result is [report/report.md](report/report.md).

## Headline results

| What I tested | MiniCPM-o 4.5 | Cascade |
|---|---|---|
| Median wait for a reply, A100, all clean-audio turns | 2.14 s, timed end to end | 1.15 s |
| Scored answers right, clean audio, interruption clips left out | 16 of 18 with the cascade's prompt, 34 of 36 with its own | 18 of 18 |
| Refused a fair request | none found | 3 of 36 replies |
| Vision answers right, 8 questions | 16 of 16, run twice | 8 of 8 |
| Questions answered at 10 dB crowd noise | 22 of 24 | 0 of 12, and 0 with noise suppression |
| Stops when interrupted, no client help | 1 of 6 runs, 6 s late. 2 of 3, 2 to 5 s late, with the cascade's prompt | cuts its audio when its voice detector hears the user, a median 0.37 s in |
| Starts talking in Chinese before the user says a word | 32 of 58 runs with the voice sample that ships with the model, 0 of 33 after switching to an English voice sample | never, it doesn't talk unprompted |
| Five-minute session | breaks down from minute 2.5 by default, works in context mode | not tested |
| Live conversations per A100 (one user talking to one avatar) | 1 | 2 when both users talk at the same instant. With all turns sent at the same instant, time to first audio went from 0.48 s alone to 0.82 s with 2, 1.8 s with 4 and 3.3 s with 8 |

MiniCPM-o's compute per 1 s chunk while speaking was 0.67 s on an A100, 0.75 s on an H100 and 1.17 s on an L40S, so the L40S can't keep up. A torch.profiler trace shows why a faster GPU doesn't help. On a second H100 a speaking chunk took 0.65 s, launched about 68,000 kernels and kept the GPU busy for only 0.29 s, so most of the time goes to launch overhead, not math. One attempt at a fix, torch.compile with CUDA graphs, made it slower. All GPU runs together cost about $11 of Modal credit.

![Cascade vs MiniCPM-o](report/figures/cascade-vs-minicpm.png)

![Compute per chunk](report/figures/compute-per-chunk.png)

*MiniCPM-o works through the conversation in 1-second slices. If a slice takes more than 1 second of GPU time, the model falls behind live speech.*

## What's in the repo

| Path | What |
|---|---|
| `report/` | The short report to read first, the full report, and three charts |
| `modal/lean-run.py` | Builds the clips and replays them through the model chunk by chunk on Modal, with a budget guard |
| `modal/cascade-baseline.py` | The comparison: voice detection, Whisper, Qwen3-VL-8B and Kokoro TTS on the same clips |
| `modal/concurrency.py` | One, two and three conversations on one GPU |
| `modal/profile.py` | torch.profiler trace of every chunk, GPU busy time against wall time |
| `eval/metrics.py` | Turns the raw per-chunk logs into the tables. Standard library only |
| `eval/charts.py` | Draws the report's charts |
| `eval/compare.py` | Scores the cascade against MiniCPM-o and summarises the concurrency runs |
| `results/demos/` | Side-by-side demos for a qualitative comparison. Five clips answered by both systems, the user and the reply on one timeline, to hear noise, vision and interruption results |
| `data/README.md` | The test data. All 26 clips and the model's spoken replies are in the repo, and this says where and what each set tests |
| `data/clip-specs.json` | Every clip, its script and the answers I scored against |
| `results/tables/` | Summary tables. The report quotes `summary.md` and `compare.md` |
| `results/raw/` | Every per-chunk log, the model's audio and Whisper transcripts |
| `docs/` | Research notes and the test plan from before the run, plus metric definitions in `lean-run.md` |

## Reproduce

Scoring and charts run anywhere from the raw logs in this repo, with no GPU:

```bash
python eval/metrics.py results/raw --out results/tables
python eval/charts.py results/raw results/tables report/figures
python eval/compare.py results/raw results/tables
python eval/profile-summary.py results/raw/runs/profile results/tables
```

The GPU runs spend Modal credit:

```bash
pip install modal==1.7.0 && modal setup
modal run --detach modal/lean-run.py::lean
modal volume get minicpm-o-45-results / results/raw
modal run modal/cascade-baseline.py::main
modal run modal/concurrency.py::main
modal run modal/profile.py
```

Library versions and the exact model revision are recorded in every run's `summary.json`.
