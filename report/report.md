# Should LiveX build its avatars on MiniCPM-o 4.5?

Numbers come from `results/tables/summary.md` and `results/tables/compare.md`. The profile is in `results/tables/profile.md`. The stage timings, memory use and Modal spend come from the run logs in `results/raw/`.

## What I did

This report, written for the LiveX AI take-home assessment, evaluates MiniCPM-o 4.5 for LiveX's real-time conversational avatars and recommends whether to use it. MiniCPM-o is an open-source, full-duplex model, meaning one model that hears, sees and speaks at the same time. I compared it with the usual alternative, a cascade, which is a chain of four small models. One detects when you stop talking (Silero VAD), one turns speech into text (Whisper), one reads the text and camera image and writes a reply (Qwen3-VL-8B), and one speaks it (Kokoro). I ran both on the same A100 GPU with the same 26 test clips and measured how fast they reply, whether they answer right, and how they handle interruptions, crowd noise and long sessions. MiniCPM-o ran twice, once with its official prompt, a short phrase that switches it into duplex mode, and once with the cascade's plain English prompts for a like-for-like comparison.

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
9. **Vision.** MiniCPM-o read cards and signs, counted shapes and described a photo, **16 of 16** across two runs, against the cascade's **8 of 8**.
10. **Long sessions.** With default settings MiniCPM-o's answers fell apart from **minute 2.5** of a five-minute session. Context mode, a setting that drops the oldest parts of the conversation, held up for the full five minutes in the one run I gave it.

So I'd revisit MiniCPM-o when its serving gets faster, or if LiveX finds that noise and speaking first matter more than reply time, and I'd rerun this harness to decide.

This is a first pass. The clips are synthetic voices over still images, and each behaviour ran once or twice. Those limits make both systems look better than they will on a real kiosk, but they apply to both.

## Scorecard

The pass marks are the ones in my test plan, `docs/test-plan.md`, written before any run. Rows without a number mark pass if the model did the job.

| Requirement | Pass mark | MiniCPM-o 4.5 | Result |
|---|---|---|---|
| Median wait for a reply, A100, timed end to end | 1.5 s or less | 2.14 s | Fail |
| Median wait for a reply, L40S | 1.5 s or less | 2.39 s | Fail |
| Questions with no answer, clean audio | under 5 percent | 0 of 32 | Pass |
| Questions with no answer, 10 dB crowd noise | under 10 percent | 2 of 24 | Pass |
| Questions with no answer, 0 dB crowd noise, as loud as the user | under 10 percent | 11 of 24 | Fail |
| Vision answers correct, 8 questions run twice | 80 percent or more | 16 of 16 | Pass |
| Makes up objects, empty hand | never | ambiguous test, the drawn palm looks like a round object | Not counted |
| Greets a person holding a HELP sign | greets | 1 of 4 runs, 0 of 1 with the English prompt | Fail |
| Starts talking in Chinese before the user says a word, with the voice sample that ships with the model | never | 32 of 58 runs | Fail |
| Any Chinese at all, after switching to an English voice sample | never | 0 of 33 runs | Pass |
| Compute per 1 s chunk while speaking, A100 | p95 under 0.85 s, none over 1 s | 0.77 s p95, 1 of 127 over 1 s | Fail, narrowly |
| Compute per 1 s chunk while speaking, H100 | p95 under 0.85 s, none over 1 s | 0.84 s p95, 0 of 127 over 1 s | Pass, narrowly |
| Compute per 1 s chunk while speaking, L40S | p95 under 0.85 s, none over 1 s | 1.49 s p95 | Fail |
| Stops talking when interrupted, no client help | within 2 s | 1 of 6 runs, 6 s late | Fail |
| Five-minute session, default settings | answers to the end | breaks down from minute 2.5 | Fail |
| Five-minute session, context mode, one run | answers to the end | 8 of 9 answered, recall right | Pass |
| Facts from the system prompt | answers them | 5 of 6 | Pass |
| Audio matches its own text, English turns | within 5 percent error | 65 of 116 turns | Fail |
| Chinese in English replies | never | 4 of 116 turns | Fail |

Here's how it did against the cascade on the same A100 and the same clips.

| Requirement | MiniCPM-o 4.5 | Cascade |
|---|---|---|
| Median wait for a reply, everyday questions, A100 end to end | 2.24 s | 1.16 s |
| Slowest 10 percent of those replies start after | 2.75 s | 1.23 s |
| Scored answers right, clean audio, interruption clips left out | 16 of 18 with the cascade's prompt, 34 of 36 with its own | 18 of 18 |
| Refused a fair request | none found by the same check | 3 of 36 replies |
| Questions answered at 10 dB crowd noise | 22 of 24 | 0 of 12, also 0 with noise suppression |
| Can speak first | yes | not as built, a person detector on the camera would add it |
| Live conversations per A100 (one user talking to one avatar) | 1 | 2 when both users talk at the same instant. With all turns sent at the same instant, time to first audio went from 0.48 s alone to 0.82 s with 2, 1.8 s with 4 and 3.3 s with 8 |

![Cascade vs MiniCPM-o](figures/cascade-vs-minicpm.png)

![Compute per chunk](figures/compute-per-chunk.png)

*MiniCPM-o works through the conversation in 1-second slices. If a slice takes more than 1 second of GPU time, the model falls behind live speech.*

![Long session](figures/long-session.png)

*Over a five-minute session, the default setting keeps the whole conversation in memory, so each second costs more GPU time and answers fall apart from minute 2.5. Context mode keeps only recent turns, so both stay flat.*

## What I tested and why

A LiveX avatar stands in for a person at a help desk. If you ask a person at an airport desk where the lounge is, you expect an answer in about a second. You expect them to stop when you interrupt, and to notice the boarding pass you're holding up. You don't expect them to start talking while you're on a phone call. And the conversation might run five minutes.

So I measured those things, then which GPU keeps up, how many conversations fit on one, and how it compares with a cascade.

MiniCPM-o 4.5 is a 9 billion parameter model from OpenBMB, built from Qwen3-8B with Whisper-medium for audio, SigLIP2 for vision and a speech decoder from CosyVoice2. It takes the conversation in 1 second chunks. Each second it gets one video frame and one second of audio, decides whether to listen or speak, and if it speaks it produces that second's text and audio. That loop is why it's interesting for avatars. It doesn't need a separate voice detector to know when the user is done, and it can notice something on camera and speak first. The paper reports benchmark scores, not reply time, interruptions or session length.

The official API takes one chunk at a time, so I replayed clips through it chunk by chunk and logged every decision, word and piece of audio. The model's decisions don't depend on GPU speed, so I ran the behaviour tests on an L40S and measured speed separately on an L40S, an A100 80GB and an H100.

I didn't record webcam footage, so the clips are synthetic. Each is a rendered still, like a person, a card with text or a shape, with a synthetic English voice asking the questions. That's the easiest input either system will ever see, so treat every accuracy number here as a ceiling.

There are 20 scripted clips plus 6 noisy copies, 26 in all, listed with their expected answers in `data/clip-specs.json`. The clips themselves and the model's spoken replies are in the repo, described in [data/README.md](../data/README.md).
- Four ask everyday questions with pauses for the answers.
- Three ask for a long answer and then interrupt it.
- Eight are vision questions, including a card swapped mid-clip and an empty hand to check for made-up objects.
- Three test speaking first, with a silent person, background chatter in an empty room, and a person holding a HELP sign.
- One puts airport facts in the system prompt and asks about them.
- One is a five-minute session that starts with a name and a flight number and asks for them back at the end.

Three of the question clips also get copies with crowd chatter mixed in at 10 dB and at 0 dB.

Every behaviour clip ran twice with different seeds, 58 runs in all. Two runs show whether a behaviour happens. They aren't enough for a tight rate, so read every rate below as rough. An answer counts as correct if its text contains an expected keyword, and I read the answers to check.

Reply time runs from the moment the user's voice actually stops, measured from the waveform, to the moment the reply's audio could start playing. For MiniCPM-o that's the end of the 1 second chunk where it starts speaking, plus that chunk's compute, plus a 0.2 second playback buffer. The behaviour runs were on an L40S, so for the A100 and H100 I add each GPU's median compute for a speaking chunk rather than each turn's own. The A100 numbers are therefore an estimate built from measured parts, so I also timed MiniCPM-o end to end on an A100, below.

MiniCPM-o ran with its official duplex prompt, "Streaming Omni Conversation.", on most clips, and with an English kiosk or FAQ prompt on the rest. The cascade got a plain English prompt that asked for brief spoken answers. That difference favours the cascade on answer length and language, so I note it wherever it matters.

Three speed runs crashed before the model saw anything, because ffmpeg couldn't extract audio from one of the official sample videos, so speed comes from the remaining clips on each GPU.

**Side-by-side demos (qualitative comparison).** Five clips in [results/demos](../results/demos/README.md) are each answered by both systems on identical input, with the user and the reply on one timeline, so you can hear the crowd noise, vision and interruption results described below.

## Results

### Which GPU keeps up?

The A100 nearly does. Listening to a 1 second chunk takes about 0.2 seconds on an A100 or H100 and 0.33 seconds on an L40S. Speaking takes 0.67 seconds at the median on an A100 and 0.77 seconds at p95 (the time 95 percent of chunks beat), and one of 127 chunks went over a second, which misses the plan's mark of none. The L40S can't keep up. Its speaking chunks take 1.17 seconds, so it falls further behind every second it talks. One L40S machine was the exception. The last four noise runs landed on it, with the same software, and its speaking chunks took 0.79 seconds against 1.15 on the other. The profile below explains why. Most of a chunk is the CPU launching GPU work, so the host's CPU matters as much as the GPU, and the same goes for the slow A100 in the concurrency runs.

The model card's 0.6 seconds isn't comparable. Its speed table gives it as the time to the first text token under vLLM on an RTX 4090, while a chunk here also writes the speech tokens and the waveform.

The model reports where a speaking chunk's time goes. On the A100, about 0.15 seconds goes to reading in the new audio and frame, 0.15 to the language model writing its tokens, 0.23 to generating speech tokens and 0.12 to turning those into a waveform. So the speech side takes more than half the time, and that's where optimization should start, not the 8B language model.

The H100 was no faster, at 0.75 seconds per speaking chunk, and every one of those four stages was slightly slower on it than on the A100. When a GPU with far more compute doesn't help, the time is going somewhere other than the math, so I profiled it on a pinned H100, timing each chunk once without the profiler and once with it. A median speaking chunk took 0.65 seconds, launched about 68,000 GPU kernels, and kept the GPU busy for only 0.29 seconds of that. So the GPU sits idle more than half of every speaking chunk while Python decides what to launch next. Listening chunks launched about 17,600 kernels for 0.11 seconds of GPU work out of 0.18. A first run that Modal moved to an H200 showed the same pattern, 0.25 seconds of GPU work per speaking chunk. That's why a faster GPU barely helps, and why the host's CPU matters. What would help is launching less.

I made one attempt at that. torch.compile in reduce-overhead mode wraps the language model in CUDA graphs, which replay a whole sequence of kernels with one launch. It didn't help. Speaking chunks went from 0.65 to 0.73 seconds on the same card. The language model is only about a fifth of a speaking chunk, and graphs need fixed shapes while the cache grows every step, so my guess is it recaptured or fell back more than it saved. I didn't dig further. A real fix means static caches and graphs around the speech decoder's token loops too, which is days of work, not an afternoon. An earlier attempt with autotuning and no graphs was worse still. The first chunk took 511 seconds to compile, and after that speaking chunks took 0.98 seconds, with 11 of 79 chunks over a second. The model's [technical report](https://arxiv.org/abs/2604.27393) points the same way. Its own PyTorch build runs at a real-time factor of 1.26 (processing time divided by audio length, so anything over 1 falls behind) on an RTX 4090 and its llama.cpp build at 0.21, which fits a model held back by Python overhead rather than by GPU math.

One conversation used 23 to 24 GB of GPU memory, rising to 26 GB by the end of the five-minute session with the window off, so a 40 GB card would also fit one.

### How long does the user wait?

On clean audio MiniCPM-o started speaking a median of 1.08 seconds after the user's voice stopped, before compute. Adding each GPU's median compute and the buffer gives 1.95 seconds on an A100 and 2.04 on an H100. On the L40S, where each turn's own compute is known, the median was 2.39 seconds.

In 8 of those 32 turns the model was still finishing an earlier answer when the user stopped, which could make a reply look early. The other 24 turns had a median of 1.09 seconds before compute, the same, so those turns don't flatter the number.

To check the A100 estimate I ran every cascade clip through MiniCPM-o on an A100 in real time, one chunk a second, and read the reply time off the clock. It runs from the end of speech to the first reply audio actually playing, after compute, the buffer and any audio still queued from an earlier answer. Over 35 answered clean-audio turns the median was 2.14 seconds and the p90, the time 90 percent of replies beat, 2.7 seconds, against the cascade's 1.15 and 1.48 over all its turns. That's about 0.2 seconds worse than the estimate, because a reply's first chunk sometimes carries text before any audio, and the estimate counted the text. No chunk finished more than 0.86 seconds after it arrived, so the A100 never fell behind. Both systems' audio opens with a short stretch of near-silence, so I also timed each reply to when speech is actually audible. MiniCPM-o's median becomes 2.68 seconds and its p90 3.24. Kokoro's answers open with 0.3 to 0.4 seconds of silence across the 12 I voiced in full, which puts the cascade near 1.5 seconds so the gap stays more or less the same. The script is eval/audible-onset.py.

People in conversation usually start answering within a few hundred milliseconds, according to Stivers and colleagues' 2009 study of turn-taking in ten languages. Two seconds will feel like a long pause, and LiveX's face model adds its own time on top.

The model also talked over the user in 16 of 32 turns. Seven were the first question in a clip, which landed while the model was still giving a greeting nobody asked for. The other nine were long answers still playing when the next question came.

### Does it stop when interrupted?

Not by itself. In all six interruption runs the model was in the middle of a long answer when the user cut in. In five it never went back to listening, and the audio it had already queued would have kept playing for 11 to 13 seconds after the user started talking. Twice it heard the interruption and answered it inside the same stream. Once it said "2 plus 2 equals 4" and went straight back to the dragon story. In the one run where it stopped, it took 6 seconds.

The official demo handles this outside the model. The client runs its own voice detector, and when it hears the user it sends a break signal that stops generation and flushes queued audio. So barge-in, stopping when the user talks over it, needs the same voice detector a cascade has. With it, both designs should stop about equally fast. In my clips the cascade's detector flagged each interruption a median of 0.37 seconds after the user started. I didn't simulate the playback being cut, so that's when a stop would begin, not a measured stop.

### Does it see the user?

This was its strongest area. It read the number and the gate sign off cards, counted three circles, named a yellow triangle and a red wall, and described the cats photo, once down to two remote controls. I left the empty-hand test out of the scores. The drawn palm looks like a round object, so when MiniCPM-o once called it a pebble with the cascade's prompt, that isn't clearly wrong. When the card changed from STOP to EXIT, it read the new card 1.44 seconds after the follow-up question ended, in both runs. That times the answer, not how fast it noticed the swap, because the question came 2 seconds after the swap.

Its text stream spelled the sign "G ATE 4 2", although the audio said it right, so captions built from the text would need cleanup. And these were clean renders. A real webcam frame has glare, motion and hands covering the card, so 18 of 18 is a ceiling. I also didn't test gestures, expressions, a second person walking in, or how quickly it notices that the scene has changed, and those matter as much as reading a card.

### Does it speak first at the right times?

This was the worst result, and part of it was my setup. In 38 of 58 runs the model started talking in the first five seconds, before the user said anything, and 32 of those openers were in Chinese, like 你好呀，想问一下你今天有什么计划吗, which asks about the user's plans for the day. Once the user spoke English it replied in English.

I'd used the reference voice that ships with the model, the short clip that sets the voice it speaks in, and that's probably a Chinese speaker. So I reran two clips, eight runs, with an English reference voice from the official demo. None had any Chinese, but it still opened unprompted in three of the eight, now in English. Then I ran all 22 cascade clips, vision included, with the English voice and the cascade's plain English prompt. None had any Chinese and none had an opener. So the English voice fixes the language, and the English prompt looks like what stops the unprompted greetings. With that prompt it also stayed quiet for a full minute with a silent person in frame and with chatter in an empty room. It still didn't react to the HELP sign. It greeted the empty lobby once at the start and said nothing when a person held up the sign.

After the opener it behaved well. With chatter in an empty room it stayed quiet for the full minute in three of four runs. With a silent person in frame it never spoke again. When a person held up a HELP sign it greeted them in one of four runs, so it didn't reliably react to the sign.

### Is the English speech clean?

Mostly. I ran Whisper large-v3 on the model's audio and compared it with the text the model said it was speaking. Across 116 English turns the median character error rate was about 1 percent, but at p90 it was 66 percent, and only 65 of 116 turns were within 5 percent. Most mismatches I read were text and audio covering slightly different stretches of time, but some were real, like "Lost and found" coming out as "Nos and phone". In four short replies Whisper heard Chinese-sounding audio under English text. This checks that audio and text agree, not how natural the voice sounds.

### How long can a session last?

The sliding window decides this. I ran the same five-minute session twice. It opens with "My name is Priya, and my flight number is U A four eight two", asks a question every 30 seconds, shows a GATE 42 sign at minute 2.5, and asks for the name and flight number back at the end.

With the window off, the default, the context grew about 5,000 tokens a minute to 24,700 by minute five, and the slowest 5 percent of chunks went from 1.26 seconds to 2.95 seconds on the L40S. The answers broke down from minute 2.5. It ignored the sign question, said "Your ears ear are popping" about flying, "It's a The" for a summary, and nothing for the name and flight number. All 19 stretches of audio in the whole run with no text behind them came from this session, and Whisper heard fragments of Chinese and Japanese in them.

In context mode the context stayed between 2,150 and 2,500 tokens and compute stayed level. It answered eight of the nine questions, skipping one about coffee, read the sign, and said "Your name is Priya and your flight number is UAF 482". The extra F was there when it first repeated the number, so that's a hearing error, not forgetting. So the default fails a kiosk-length conversation and context mode fixes it, at least for five minutes and one fact.

### Facts in the prompt, and noise

With airport facts in the system prompt it got five of six answers right, including the ones asked after a minute of small talk. The miss landed while it was still giving its unprompted opener.

At 10 dB of crowd noise, where the user is clearly louder, it gave no answer to 2 of 24 questions and got 10 of 12 scored answers right, against 13 of 14 on clean audio. At 0 dB, where the crowd is as loud as the user, it gave no answer to 11 of 24 and got 7 of 12 right.

## Compared with a cascade

A cascade splits the job. A voice detector decides when the user is done, a speech recognizer transcribes the turn, a language model answers, and text-to-speech speaks the first sentence while the rest is still being written. I built one from open models. Silero VAD ended a turn after half a second of silence, Whisper large-v3-turbo transcribed it, Qwen3-VL-8B answered from the transcript and the latest camera frame, and Kokoro-82M spoke. It ran on the same A100 in plain transformers, like MiniCPM-o, on the same clips, with reply time measured from the same waveform end of each question. It used 20 GB of GPU memory. Each clip ran once with greedy decoding.

The table compares the cascade with the main MiniCPM-o runs, two seeds each with the official prompt. To make it fair I also ran MiniCPM-o on the cascade's terms, one run per clip with the cascade's prompts, the English voice and greedy decoding, timed end to end on the A100. Those results are in `results/tables/compare.md` and follow the table.

| Clips | Cascade median | MiniCPM-o median | Cascade right | MiniCPM-o right |
|---|---|---|---|---|
| Everyday questions | 1.16 s | 1.95 s | 7 of 7 | 13 of 14 |
| Vision | 1.11 s | 2.07 s | 8 of 8 | 16 of 16 |
| Facts in the prompt | 1.28 s | 1.82 s | 3 of 3 | 5 of 6 |
| Interruption clips | 1.11 s | 1.75 s | 3 of 3 | 2 of 6 |
| Crowd noise | no answers | 1.52 s | none | 17 of 24 |

On the cascade's terms MiniCPM-o got 16 of 18 scored answers right on clean audio, against the cascade's 18 of 18. Reading them, one miss was "5 6" for 56, the text stream splitting a number, and one was the Everest answer still running when the ocean question came. The empty-hand clip is left out, since the drawn palm looks like a round object and its answer, "a smooth stone or a polished pebble", isn't clearly wrong. It waited a median 2.24 seconds on everyday questions against the cascade's 1.16, and it talked over the user in 7 of 36 clean turns, down from 16 of 32, because it no longer greeted anyone unprompted. It still kept telling the dragon story when interrupted.

Across all its answers, the cascade's median of 1.15 seconds splits into 0.56 seconds for the voice detector's silence wait, 0.11 for Whisper, 0.20 for Qwen3-VL to write its first sentence and 0.09 for Kokoro to start, plus the same 0.2 second buffer. Half of it is the silence wait. A smarter end-of-turn model could cut that, which is the usual next step for cascades.

Noise is where the cascade broke. The crowd in my noisy clips is other people talking, and the voice detector heard that as the user still speaking, so it never ended a turn. Raising its threshold from 0.5 to 0.9 didn't help either, 0 of 24 answered. So I put a noise suppression model in front of it, SepFormer trained on speech mixed with cafe and bar noise, running in 1 second blocks at about 2 percent of real time. It still answered 0 of 24. SepFormer removes noise that doesn't sound like speech, and babble is speech, so the detector still heard someone talking. A cascade in a crowd needs a model that follows one speaker, or a close microphone, and I didn't test either. MiniCPM-o needed neither at 10 dB, though with its own prompt it lost half its answers at 0 dB. On the cascade's terms it answered 23 of 24 noisy questions and got 8 of 12 scored answers right. That's its clearest advantage.

The cascade wasn't flawless. Its prompt asked for brief answers, and it took that too far. It refused to tell the dragon story and refused two off-topic airport questions with "Not my area", 3 of its 36 replies. It also put emoji in its text, which Kokoro would read aloud or skip. These are prompt problems, but they're real, and the brief-answer prompt also made its first sentences short, which helps its reply time.

I didn't run the hosted alternatives, like OpenAI's Realtime API or Gemini Live, because LiveX's question was about an open model it would host itself. Qwen3-Omni, the closest open rival, reports 234 milliseconds to first audio in its technical report, measured by its authors in a cold start with no history. It's a 30B mixture-of-experts model, so it needs more memory than either system here, and I didn't test it.

## Several conversations on one GPU

MiniCPM-o's duplex API keeps one session per model copy, so serving more people means more copies. I ran one, two and three sessions on one GPU, each in its own process with its own copy, each fed the same 45 second clip in real time. A session keeps up if no chunk finishes more than a second after it arrives. That's how the official multi-worker demo runs, but batching sessions inside one process might do better.

I ran the sweep twice on an A100 and an H100. One session on the H100 kept up in one run, with its worst chunk 0.9 seconds late, and missed narrowly in the other at 1.4 seconds. Two sessions on the H100 missed in both runs, at 1.05 and 1.45 seconds, and three fell about 3 seconds behind. On the A100 in the first run, one session kept up, two fell 2 seconds behind and three fell 12 seconds behind. Each session took 24 GB, so compute was the limit, not memory.

The second A100 ran about 2.5 times slower than every other A100 I used and fell 17 seconds behind with one session. Same image, same code, same clip. I didn't find out why, but it's a reason to check each machine before it serves conversations.

So plan on at most one conversation per GPU. A single session missed real time in two of the four tries, once on the slow A100, so check each machine before it serves conversations.

## Does it fit an avatar?

MiniCPM-o produces text and 24 kHz audio, one second at a time. It doesn't produce lip shapes, expressions or gestures. So LiveX's face model would animate the lips from the audio, as audio-driven talking heads do today. The same is true of a cascade. Either way the language model can be swapped later without retraining the face.

The timing is the hard part. A user's wait is the language model's reply time, plus the face model's first frame, plus the network to the kiosk, plus any echo cancellation in front of the mic. The face and the network might add a few hundred milliseconds between them, so MiniCPM-o lands near two and a half seconds and the cascade near one and a half. MiniCPM-o's floor is built into its design. It decides only at the end of each 1 second chunk, so a question that ends early in a chunk waits for the rest of that second before compute even starts. A cascade's floor is the voice detector's silence wait, which a better end-of-turn model can shrink.

A kiosk will also need to look things up, like the nearest coffee shop or a flight's gate. I didn't test that. MiniCPM-o can't call tools in duplex mode, listening and speaking at the same time, since its maintainers say duplex wasn't trained on text input or tool calls, which exist only in its turn-by-turn mode. So anything beyond the system prompt needs a workaround, while the cascade's Qwen3-VL supports tool calls between turns.

A few smaller things follow from the design.
- The face has to stop when the user interrupts, not only the audio. The client's voice detector should cut the audio queue and the animation together.
- The camera gets one frame a second, so a wave shorter than a second can fall between frames. A held-up card is fine.
- Each avatar can have its own voice from a short reference clip, which matters for a brand. The clip also sets the opening language, so it has to be chosen with care.
- A kiosk speaker feeds the avatar's own voice back into the mic, so either design needs echo cancellation in front of it.

## Safety

I didn't red-team it, so this rests on published work. MiniCPM-o's own [technical report](https://arxiv.org/abs/2604.27393) has no safety section, and lists unintended mixing of English and Chinese and weak robustness in long streaming sessions as known limitations. [Omni-SafetyBench](https://arxiv.org/abs/2508.07173) tested the older MiniCPM-o 2.6, not 4.5. Harmful requests got through 18 percent of the time as plain text and 60 percent of the time when the same request was split across audio and video, against 37 percent for Gemini 2.5 Flash on the audio and video split. [Omni-UBench](https://arxiv.org/abs/2610.31713) used MiniCPM-o 4.5 as a filter that flags unsafe requests, and it wrongly flagged the fewest safe requests of any model there but caught fewer unsafe ones than most. No paper I found compares a cascade with MiniCPM-o directly, so the case for the cascade here is about where a filter can go, not a measured gap. [JALMBench](https://arxiv.org/abs/2505.17568) tested 12 speech models, not including MiniCPM-o, and plain harmful requests got through 21.5 percent of the time when spoken against 17.0 percent as text. A text filter, Llama Guard 3, run on those models' replies cut the average success across all its attacks from 53.7 to 35.7 percent. A cascade can run that kind of filter on the transcript before the language model answers, while MiniCPM-o can only be checked on its text output, which it speaks as it writes. Cascades aren't immune either. In [one study](https://arxiv.org/abs/2502.00735) an adaptive attack played over the air broke a Whisper and Qwen2 cascade 78 percent of the time, close to GPT-4o's 83 percent.

## Live check with a webcam

I tried OpenBMB's public demo with a real webcam from New York on December 13. It's served from mainland China, and each reply took 30 seconds or more, so a live check wasn't possible and its timing says nothing about the model next to the numbers above. Testing with real camera footage on our own GPU is the first next step.

## Cost

At Modal's list price an A100 80GB costs $2.69 an hour, about $3 with CPU and memory. At one conversation per GPU that's about $3 per conversation-hour, or 25 cents for a five-minute conversation if the GPU is never idle. A kiosk fleet won't keep every GPU busy, so the real cost depends on traffic.

The cascade should serve more, but I didn't prove how many. I ran 1, 2, 4 and 8 conversations on one A100, in one process sharing one copy of each model with no batching, each replaying the same clip on the clock with starts spread over one 11 second turn gap. The median reply stayed at 1.26 seconds and the slowest at 1.6 seconds for every count. But each turn used the GPU for under 0.9 seconds and the turns of eight conversations arrived about 1.4 seconds apart, so no two requests were ever in flight at once. The test shows the GPU sat idle between turns, not that one GPU can serve a whole event. It also didn't test real-time faces, or eight different camera feeds, since every conversation replayed the same clip. So I ran a real burst test. On one A100 I ran 1, 2, 4 and 8 conversations, each on its own clip and camera frames, and sent every conversation's turn at the same instant, four rounds each. The logs confirm all N requests were in flight together. Time from the end of a turn to the first audio, before the voice detector's half-second wait and the 0.2 second playback buffer, went from a median 0.48 seconds alone to 0.82 with two, 1.8 with four and 3.3 with eight, with p90s of 0.84, 1.23, 3.4 and 5.5 seconds. So in the worst case, where everyone talks at once, one A100 handles two live conversations within 1.5 times the single-conversation p90, about $1.50 per conversation-hour. Real turns rarely land together, so the true capacity is above two, but I didn't measure where. The test was unbatched, one copy of each model in one process, with four samples per conversation at each level, and it left out rendering a face and network time. A batching server would likely do better. The raw log is `results/raw/runs/cascade-A100/burst.json`. The table is in `results/tables/compare.md`.

Everything in this report, both systems and all the reruns, cost about $11 of Modal credit.

## License

MiniCPM-o's weights and code are Apache-2.0, so LiveX could use it commercially without a separate agreement. The parts it's built from are Apache-2.0 too, going by their Hugging Face model cards, which covers Qwen3-8B, SigLIP2, Whisper-medium and CosyVoice2. The cascade's parts are open as well. Qwen3-VL-8B and Kokoro-82M are Apache-2.0, and Whisper large-v3-turbo is MIT. That's a license check, not a legal review, and nobody outside OpenBMB knows exactly what data the model was trained on.

## What I'd do next

First, record real webcam sessions at a LiveX-like kiosk and rerun both systems through the same harness, because synthetic voices over still images are the easiest possible input. Second, try a cascade front end that follows one speaker, since generic noise suppression didn't save it in babble. Third, capture MiniCPM-o's per-token loops in CUDA graphs, since the profile shows the GPU idle more than half of each chunk, and try the int4 llama.cpp build, which I didn't run. After that, run 20-minute sessions in context mode, and find a prompt or rule that makes it greet someone holding up a sign.

## Appendix

- Reproduce: see the README. Scoring and charts run from the raw logs in the repo with no GPU.
- Versions: Python, torch, transformers and the model revision are recorded in every run's `summary.json`.
- Tables: `results/tables/summary.md` for MiniCPM-o, `results/tables/compare.md` for the cascade and concurrency.
- Metric definitions: `docs/lean-run.md`.
