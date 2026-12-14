# Should LiveX build its avatars on MiniCPM-o 4.5?

This is the short version of the report. The full version with every result is at [github.com/Khanjan25/livex-minicpm-o-eval/blob/main/report/report.md](https://github.com/Khanjan25/livex-minicpm-o-eval/blob/main/report/report.md). The code, raw logs and tables are at [github.com/Khanjan25/livex-minicpm-o-eval](https://github.com/Khanjan25/livex-minicpm-o-eval).

## What I did

This report for the LiveX AI take home assessment evaluates MiniCPM-o 4.5 for LiveX's real-time conversational avatars and includes my recommendation. MiniCPM-o is an open-source, full-duplex model, meaning one model that hears, sees and speaks at the same time. I compared it with the usual alternative, a cascade, which is a chain of four small models. One detects when you stop talking (Silero VAD), one turns speech into text (Whisper), one reads the text and camera image and writes a reply (Qwen3-VL-8B), and one speaks it (Kokoro). I ran both on the same A100 GPU with the same 26 test clips and measured how fast they reply, whether they answer right, and how they handle interruptions, crowd noise and long sessions. MiniCPM-o ran twice, once with its official prompt, a short phrase that switches it into duplex mode, and once with the cascade's plain English prompts for a like-for-like comparison.

## Recommendation

I would not use MiniCPM-o 4.5 as the core of the avatar today. Building on the cascade would be more practical, with the ability to switch easily to MiniCPM later if there is a future improvement to that lineup.

Key reasons behind this recommendation:

1. **Latency.** A user waits a median **2.14 s** for MiniCPM-o to start replying and **1.15 s** for the cascade, on the same A100. Timed to audible speech it's about **2.7 s vs 1.5 s**, so the gap stays more or less the same.
2. **Accuracy.** On the cascade's prompts the cascade got **18 of 18** scored answers right and MiniCPM-o **16 of 18**. With its official prompt MiniCPM-o got **34 of 36**. The empty-hand test is left out of these counts, because the drawn palm looks like a round object, so a model that calls it a stone isn't clearly wrong. The cascade's prompt made it refuse **3 of 36** fair requests.
3. **Interruptions.** MiniCPM-o kept talking in **5 of 6** interruption runs with its own prompt, and stopped **2 to 5 s** late with the cascade's prompt. The cascade cuts its audio as soon as its voice detector hears the user.
4. **Cost per live conversation.** MiniCPM-o needs a **whole A100 per live conversation** (one user talking to one avatar). One A100 running the cascade kept up with **2 live conversations** happening at the same instant, and slowed sharply at 4.
5. **Language.** With the voice sample it ships with, MiniCPM-o started talking in Chinese in **32 of 58** runs. An English voice sample fixed it, **0 of 33**.
6. **Safety.** A cascade can run a standard text filter on what the user said before the model answers. MiniCPM-o's audio goes straight into the model, so it can only be checked on its output.
7. **Crowd noise, MiniCPM-o's edge.** With background chatter 10 dB quieter than the user, MiniCPM-o answered **22 of 24** questions and the cascade **0**, even with a noise filter in front of it.
8. **Speaking first, also MiniCPM-o's edge.** It can greet someone it sees. The cascade as I built it can't, though a small person detector on the camera would add that.

If MiniCPM-o's serving got much faster, I'd test it again for kiosks in noisy places.

| What I measured | MiniCPM-o 4.5 | Cascade |
|---|---|---|
| Median wait for a reply, A100, timed end to end | 2.14 s | 1.15 s |
| Scored answers right, clean audio | 16 of 18 with the cascade's prompt, 34 of 36 with its own | 18 of 18 |
| Vision answers right | 16 of 16 | 8 of 8 |
| Questions answered at 10 dB crowd noise, the moderate level | 22 of 24 | 0 of 12, and 0 of 24 with noise suppression |
| Stops talking when interrupted, no client help | 1 of 6 runs, 6 s late. 2 of 3, 2 to 5 s late, with the cascade's prompt | cuts its audio when its voice detector hears the user, a median 0.37 s in |
| Starts talking in Chinese before the user says a word | 32 of 58 runs with the voice sample that ships with the model, 0 of 33 after switching to an English voice sample | never, it doesn't talk unprompted |
| Five-minute session | breaks down from minute 2.5 by default, works in context mode | not tested |
| Live conversations per A100 (one user talking to one avatar) | 1 | 2 when both users talk at the same instant. With all turns sent at the same instant, time to first audio went from 0.48 s alone to 0.82 s with 2, 1.8 s with 4 and 3.3 s with 8 |
| GPU cost per conversation-hour, A100 on Modal | about $3 | about $1.50 at two per GPU, the worst case where everyone talks at once |

![Cascade vs MiniCPM-o](figures/cascade-vs-minicpm.png)

## What I tested

A LiveX avatar stands in for a person at a help desk. You expect that person to answer in about a second, stop when you interrupt, notice what you hold up, and not interrupt while you're on the phone. So I measured those things.

MiniCPM-o takes a conversation in 1 second chunks. Each second it gets one video frame and one second of audio, decides whether to listen or speak, and writes that second's text and speech. Its official API works one chunk at a time, so I replayed clips through it chunk by chunk on Modal GPUs and logged every decision, word and piece of audio.

The clips are synthetic. Each is a rendered still, like a person or a card with text, with a synthetic English voice asking questions. Every clip and every spoken reply is in the repo, described in [data/README.md](../data/README.md). There are 26 of them, covering everyday questions, interruptions, vision, speaking first, facts in the prompt, crowd noise at two levels and a five-minute session. Five of them in [results/demos](../results/demos/README.md), side-by-side demos for a qualitative comparison, each answered by both systems, play the user and the reply on one timeline, so you can hear the crowd noise, vision and interruption results described below. Reply time runs from when the voice actually stops in the waveform to when reply audio starts playing, with a 0.2 second playback buffer. The full scorecard against my test plan's pass marks is in the [full report](report.md#scorecard).

## What decided it

**Reply time.** The cascade's 1.15 seconds is half the voice detector waiting for half a second of silence, and a better end-of-turn model can shrink that. MiniCPM-o's shortest possible wait is set by its design. It only decides at the end of each second, so a question that ends early in a chunk waits out the rest of that second before compute starts. A face model and the network add a few hundred milliseconds to either system. Stivers and colleagues found in 2009 that people in conversation usually answer within a few hundred milliseconds, so two and a half seconds will feel slow. [More on reply time](report.md#how-long-does-the-user-wait).

**Why a faster GPU doesn't help.** The H100 was no faster than the A100, so I profiled it. A speaking chunk took 0.65 seconds on an H100 and launched about 68,000 GPU kernels, but the GPU was busy for only 0.29 seconds of that. The rest is Python deciding what to launch next. That's also why the same GPU ran 30 percent faster or 2.5 times slower on different machines. I tried torch.compile with CUDA graphs on the language model, the standard fix for launch overhead, and it made chunks slower, 0.73 seconds. A real fix means static caches and graphs around the speech decoder's loops too, which is days of work. The model's [technical report](https://arxiv.org/abs/2604.27393) points the same way. Its own PyTorch build runs at a real-time factor of 1.26 (processing time divided by audio length, so anything over 1 falls behind) on an RTX 4090 and its llama.cpp build at 0.21, which fits a model held back by Python overhead rather than by GPU math. The L40S can't keep up at all. [GPU and profile details](report.md#which-gpu-keeps-up).

**Interruptions.** In five of six interruption runs with its own prompt MiniCPM-o kept going, and its queued audio would have played for another 11 to 13 seconds. With the cascade's prompt it stopped in two of three, but 2 to 5 seconds late. The official demo handles this with a voice detector in the client that cuts generation, which is the same part a cascade already has. So it isn't a reason to choose MiniCPM-o. [Interruption details](report.md#does-it-stop-when-interrupted).

**Noise.** The crowd in my noisy clips is other people talking. The cascade's voice detector heard that as the user still speaking and never ended a turn, at either threshold I tried. A noise filter, SepFormer, trained on cafe and bar noise, didn't help, because babble is speech. A cascade in a crowd would need a model that follows one speaker, or a close mic. MiniCPM-o needed neither at 10 dB, though it lost about half its answers at 0 dB, heavy noise where the crowd is as loud as the user. [The cascade comparison in full](report.md#compared-with-a-cascade).

**No tools mid-conversation.** I didn't test real kiosk tasks like finding the nearest coffee shop or booking something, which need the model to look things up. MiniCPM-o can't do that in duplex mode (listening and speaking at the same time, the mode tested here). Its maintainers say duplex wasn't trained on text input or tool calls, which exist only in its turn-by-turn mode, so anything beyond what fits in the system prompt needs a workaround. The cascade's Qwen3-VL supports tool calls between turns. I only tested facts placed in the prompt, where MiniCPM-o got 5 of 6.

**Safety.** I didn't red-team either system, so this rests on published work. [Omni-SafetyBench](https://arxiv.org/abs/2508.07173) tested the older MiniCPM-o 2.6, not 4.5, and harmful requests got through 18 percent of the time as plain text and 60 percent of the time when split across audio and video. I found no test of how often 4.5 itself can be talked into harmful answers. Across 12 speech models in [JALMBench](https://arxiv.org/abs/2505.17568), harmful requests got through more often spoken than typed, 21.5 percent against 17.0, and a standard text filter cut the average attack success from 53.7 to 35.7 percent. A cascade can run that filter on the user's words before the model answers. MiniCPM-o hears the audio directly, so it can only be checked on what it says, as it says it.

**Vision.** It read cards and signs, counted shapes and described a photo, 16 of 16 across two runs. When the card changed mid-clip it read the new one. These were clean renders, so this is best-case performance, and real camera footage will likely score lower. Its one odd answer, a pebble in an empty hand, came from a test that turned out ambiguous, since the drawn palm looks like a round object.

**Problems with fixes.** With the reference voice (a short audio clip that sets the voice the model speaks in) that ships with the model, 32 of 58 runs opened in Chinese before anyone spoke. Its [technical report](https://arxiv.org/abs/2604.27393) lists unintended mixing of English and Chinese and weak robustness in long streaming sessions as known limitations, and it has no safety section. With an English reference voice and a plain English prompt, none of 33 runs had any Chinese, and with the English prompt it didn't open unprompted on any of 22 clips. With that prompt it also stayed quiet for a full minute with a silent person in frame and with chatter in an empty room. It still didn't react to the HELP sign. It greeted the empty lobby once at the start and said nothing when a person held up the sign. With the default settings its context grew without limit and answers fell apart from minute 2.5 of a five-minute session. Context mode (a setting that drops the oldest parts of the conversation so its memory stays a fixed size) held the context near 2,500 tokens and it answered 8 of 9 questions, including recalling the user's name and flight number at the end. That was one run. [Session length](report.md#how-long-can-a-session-last) and [speaking first](report.md#does-it-speak-first-at-the-right-times) are covered in full.

## Fit and cost

MiniCPM-o outputs text and 24 kHz audio. LiveX's face model would animate lips from the audio, the same as with a cascade, so the language model can be swapped later without retraining the face. Each avatar can get its own voice from a short reference clip. The face must stop with the audio on an interruption, and a kiosk needs echo cancellation in front of the mic for either design.

On Modal an A100 costs about $3 an hour with CPU and memory. At one conversation per GPU that's 25 cents for a five-minute conversation if the GPU is never idle. Then I tested real simultaneous load. On one A100 I ran 1, 2, 4 and 8 conversations, each on its own clip and camera frames, and sent every conversation's turn at the same instant, four rounds each, so the logs show all N requests in flight together. Time from the end of a turn to the first audio, before the voice detector's half-second wait and the playback buffer, went from 0.48 seconds alone to 0.82 with two, 1.8 with four and 3.3 with eight, with p90s of 0.84, 1.23, 3.4 and 5.5. So when everyone talks at once one A100 handles two live conversations, about $1.50 per conversation-hour. Real turns rarely land together, so the true number is somewhere above two, but I didn't measure where. This was unbatched, one copy of each model in one process, and it didn't include rendering a face, network time, or more than four samples per conversation at each level. A test with overlapping turns would settle the real cost per conversation-hour. The weights of MiniCPM-o and every cascade part are Apache-2.0 or MIT. All the runs here cost about $11. [Concurrency runs](report.md#several-conversations-on-one-gpu).

## Limits

Every input is synthetic, a TTS voice over a still image, which is the easiest input either system will see. Most behaviour clips ran twice and the cascade ran once, so the rates are rough. I didn't test gestures, expressions, a second person walking in, real webcam footage, or the int4 llama.cpp build.

## Live check with a webcam

I tried OpenBMB's public demo with a real webcam from Florida. It's served from China, and each reply took 30 seconds or more, so a live check wasn't possible and its timing says nothing about the model next to the numbers above. Testing with real camera footage on our own GPU is the first next step.

## What would change my mind

Faster serving alone wouldn't close the gap. If a speaking chunk took only its 0.29 seconds of real GPU work, the wait would still be about 1.7 seconds, because the 1 second chunk sets the shortest possible wait. MiniCPM-o would need shorter chunks too, and its paper found those hurt answer quality. Real kiosk recordings where the cascade's turn detection keeps failing in crowds would make MiniCPM-o's noise handling worth its cost. The harness in this repo reruns both systems on new clips, so either test is a day's work.

**A closing note.** This was my first time working with a full-duplex model, and I enjoyed it, mostly because it surprised me. I came in expecting the full-duplex model to outperform the cascade on latency at the very least, but it was interesting to get an understanding of the nuances between the two systems.

I haven't used a LiveX kiosk, but I've used airport kiosks, and they're most useful when you're new to a city. Someone without mobile data can still ask for directions and see a map. From the demos I watched online, the product manages to be genuinely helpful whilst still being engaging or entertaining, and I would love to help build this cool tech!
