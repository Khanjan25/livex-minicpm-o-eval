# Should LiveX build its avatars on MiniCPM-o 4.5?

DRAFT. Sections marked `[RESULT]` get filled from `results/tables/summary.md` once the Modal run finishes. Everything else is written.

## Recommendation

`[RESULT]` One paragraph. Yes, no, or yes for some uses and not others, with the three numbers that decide it. Likely candidates are wall-clock reply latency on the GPU that keeps up, missed turns, and how long a session lasts before the output degrades.

## What a LiveX avatar needs

A LiveX avatar stands in for a person at a help desk or on a website. If you walk up to a person at an airport desk and ask where the lounge is, you expect an answer in about a second, you expect them to stop talking when you interrupt, and you expect them to notice the boarding pass you're holding up. You don't expect them to start talking to you while you're on a phone call. And a conversation there can easily run five minutes.

So I tested seven things. How long the user waits for a reply. Whether the model misses turns or talks over people. Whether it stops when interrupted. Whether it sees what's in front of it, and how fast it notices when that changes. Whether it speaks up at the right moments and stays quiet otherwise. Whether its English speech is clean, with no Chinese slipping in. And how long a session lasts before quality drops. On top of that, which GPU keeps up in real time, and what that means for cost.

The pass marks I used are my own judgment, not LiveX's numbers. A median reply in 1.5 seconds or less, under 5 percent missed turns, at least 80 percent correct on the vision questions, zero Chinese in English sessions, and under 0.85 seconds of compute for each 1 second chunk of input on the GPU I'd recommend.

## The model in one page

MiniCPM-o 4.5 is a 9 billion parameter model from OpenBMB that hears, sees and talks at the same time. It takes the conversation in 1 second chunks. Every second it gets a video frame and a second of audio, and it decides whether to keep listening or to speak, and if it speaks it produces text and audio for that second. The LLM inside it is Qwen3-8B, with a Whisper-medium encoder for audio, a SigLIP vision encoder and a small speech decoder on the output side.

Because it decides every second, it doesn't need a separate voice activity detector to know when you've finished talking, and it can in principle notice something in the video and speak first. That full-duplex loop is what makes it interesting for avatars. A cascaded system that runs speech recognition, then an LLM, then text to speech has to wait for each stage to finish.

The paper reports benchmark scores. It doesn't measure what an avatar user would feel, like reply latency, interruptions, or how long a session lasts. The demo team says the model needs about 0.9 seconds of compute per 1 second chunk on an A100, which leaves almost no room, and recommends keeping the context under 8K tokens. One user reported garbage output after about 100 seconds. The code has a sliding window that might fix that, but it's off by default.

The model is Apache-2.0 licensed, so LiveX could use it commercially. `[CHECK]` I haven't verified the licenses of the upstream parts myself.

## How I tested it

The official API takes one 1 second chunk at a time and reports what the model did with it. So I built clips, fed them to the model chunk by chunk and logged every decision, every word and every bit of audio. Because I replay the same clip, the input is identical every run, and the model's decisions don't depend on how fast the GPU is. That means I could run the behaviour tests on the cheapest GPU that fits the model and measure speed separately on faster ones.

The clips are synthetic. I didn't record webcam footage, so each clip is a rendered still of a person, a card with text, or a shape, with a synthetic English voice asking the questions. That's weaker than a real face and a real room, and I'd expect real webcam video to be harder for the vision tests. The upside is that I know exactly when each question ends, so reply latency is measured from the true end of speech, with no detector in between. All the clips and their expected answers are in `data/2026-12-13-clip-specs.json`.

There are 20 clips. Four ask everyday questions with pauses for the answers. Three ask for a long answer and then interrupt it. Eight are vision questions, including a card that gets swapped mid-clip and an empty hand to check for made-up objects. Three test speaking first, with someone sitting silently, background chatter in an empty room, and a person holding up a sign that says HELP. One gives the model facts in its system prompt and then asks about them. One runs a six-minute session that starts with a name and a flight number and asks for them back at the end. Three of the question clips also get a copy with crowd noise mixed in at 10 dB and another at 0 dB.

The model samples its output, so every behaviour clip runs twice with different seeds. The proactive clips run with two system prompts, the default one and a kiosk greeter prompt. The long session runs with the sliding window off and in its context mode.

Latency in this report means two things. Replay latency is the time from the end of the user's question to the end of the 1 second chunk where the model starts speaking. It doesn't depend on the GPU. Wall-clock latency adds the measured compute for that chunk and a 0.2 second playback buffer, which is what a user would actually wait if the GPU keeps up.

Hardware was Modal. Behaviour tests ran on an L40S. Speed was measured on an L40S, an A100 80GB and an H100, plus one H100 run with torch.compile. The whole run cost `[RESULT]` of Modal's free credit.

## Results

These numbers come from 54 behaviour runs on an L40S. Each clip ran twice with different seeds, except the long session, which ran once per window mode. Full tables are in `results/tables/`.

### Does it keep up in real time?

`[RESULT]` Waiting on the H100 and A100 runs. The L40S already shows the shape of the problem. When the model is listening, a 1 second chunk takes about 0.33 seconds. When it's speaking, the same chunk takes about 1.15 seconds, because it also has to generate speech tokens and turn them into audio. So on an L40S the model falls behind every second it talks, and audio would arrive later and later through a long answer. Peak GPU memory was about 23 GB in every short run and 26 GB at the end of the long one, so one conversation fits easily on a 48 GB card.

### How long does the user wait?

On clean audio the model never missed a question. Across 32 turns in the everyday question clips, it started speaking a median of 0.66 seconds after the user stopped, and 90 percent of replies started within 1 second. That's measured in replay time, which leaves out compute. On the L40S, adding the measured compute for that chunk and a 0.2 second playback buffer gives a median wait of 1.9 seconds. `[RESULT]` H100 wall-clock number.

The model also talked over the user in 16 of those 32 turns. Seven of them were the first question in a clip, when the model was still in the middle of a greeting it started before anyone spoke, which I come back to below. The other nine were long answers still playing when the next question came, 8 to 10 seconds later.

### Does it stop when interrupted?

Mostly not. In all six interruption runs the model was in the middle of a long answer when the user cut in with a new question. In five of the six it kept talking until the clip ended, 8 seconds later. Sometimes it heard the interruption and answered it inside the same stream. In one run it said "2 plus 2 equals 4" and then went straight back to the dragon story. In one run it did stop and go back to listening, about 6 seconds after the interruption started.

The official demo handles this outside the model. It has a break signal the client sends when it hears the user, which stops generation and flushes the queued audio. So LiveX would need its own voice activity detection on the client to handle barge-in. The model won't do it by itself, at least with these settings.

### Does it see the user?

This was its strongest area. It answered all 18 vision questions correctly. It read a number off a card, counted three circles, named a yellow triangle and a red wall, and described the cats photo down to the two remote controls. When the card changed from STOP to EXIT mid-clip, it read the new card correctly 0.8 seconds after the question ended, in both runs. When the person held up an empty hand, it said they weren't holding anything instead of making up an object.

One caveat on reading text. It saw GATE 42 correctly, but its text stream spelled it "G ATE 4 2". The spoken audio is probably fine, and the Whisper check will confirm it. But anything LiveX does with the text, like captions or logging, would need cleanup.

These are clean rendered images, much easier than a real webcam frame with glare, motion and a hand half covering the card. I'd treat 18 of 18 as a ceiling, not a forecast.

### Does it speak first at the right times?

This is the worst result in the run. In 38 of 54 runs the model started talking in the first second, before the user said anything, and 32 of those openers were in Chinese, like 你好呀，想问一下你今天有什么计划吗, which asks what the user's plans are for today. It happened with the default system prompt and with the English kiosk and FAQ prompts too, though less often with the English ones. After the opener it switched to English as soon as the user spoke English, and I saw no Chinese in any reply to an English question.

My guess is that the reference voice is the cause. Every session starts by feeding the model a short clip of the voice it should use, and I used the sample voice that ships with the model, which is probably a Chinese speaker. `[RESULT]` English reference voice rerun, if it ran.

After the opener, the model was well behaved. With background chatter in an empty room it stayed quiet for the full minute in three of four runs. When a person sat silently in frame, it never spoke again after the opener. When a person appeared holding a HELP sign, it greeted them in one of four runs, so it didn't reliably react to the sign either.

### Is the English speech clean?

`[RESULT]` Whisper word error rate against the model's own text, and any Chinese in the audio.

### How long can a session last?

This is where the sliding window decides everything. I ran the same five-minute session twice. It opens with "My name is Priya, and my flight number is U A four eight two", then asks a question every 30 seconds, shows a GATE 42 sign at minute 2.5, and asks for the name and flight number back at the end.

With the window off, which is the default, the context grew by about 5,000 tokens a minute and reached 24,700 tokens by minute five. Compute grew with it, and by minute five the slowest 5 percent of chunks took 2.8 seconds each. The answers fell apart at about the same point. Up to minute two it answered every question well. At minute 2.5 it gave no answer to the sign question, then said "Your ears ear are popping" to the question about flying, nothing to the capital of Australia, "It's a The" when asked for a summary, and nothing when asked for the name and flight number.

With the window in its context mode, the context stayed flat at about 2,400 tokens and compute stayed at its usual level. It answered eight of the nine questions, skipping only the coffee one, and it read the sign and answered the recall question with "Your name is Priya and your flight number is UAF 482." It added an F to the flight number, and it had made the same mistake when it first repeated it, so that's a hearing error, not forgetting.

So the default setting fails a kiosk-length conversation, and context mode fixes it, at least for five minutes and one remembered fact.

### Can it hold business facts?

Yes, when the facts are in the system prompt. Asked for the Wi-Fi password, the lounge and lost and found, it got five of six answers right, and the facts asked after a minute of unrelated questions were as accurate as the first one. The miss was the very first question in one run, which landed while the model was still giving its unprompted opener. In the other run it spelled the password "SKY2 026", the same token splitting as GATE 42.

### Noise

At 10 dB of crowd noise, which is roughly a busy airport, the model still answered every question and got six of eight scored answers right, against 13 of 14 on clean audio. At 0 dB, where the crowd is as loud as the user, it missed half the questions completely.

## What goes wrong

- **It greets in Chinese.** In most sessions the first thing it says, before anyone has spoken, is a Chinese greeting. For a US kiosk that's a showstopper until it's fixed.
- **It won't be interrupted.** In five of six runs it kept talking through an interruption. In one it answered the new question and went back to the story mid-sentence.
- **It fades in long sessions with default settings.** By minute five with the window off it stopped answering, and each chunk took up to 2.8 seconds.
- **It can't keep up on an L40S while speaking.** About 1.15 seconds of compute for every 1 second of speech.

## Cost

`[RESULT]` The model needs one GPU per conversation in BF16. At Modal's list price, the GPU that keeps real time costs `[RESULT]` an hour, so a five-minute conversation costs about `[RESULT]`. Running several conversations on one H100 and an INT4 build through llama.cpp could both cut that, but I didn't test either in this run.

## Risks and workarounds

`[RESULT]` Fill from the results, but these are the likely ones.
- Session length, if quality drops after a couple of minutes. The sliding window's context mode is the first thing to try, and a hard session reset with a short summary is the fallback.
- Business logic. In duplex mode the model only takes audio and video, so LiveX's FAQ, bookings or retrieval would have to go in the system prompt or through a turn-based side path. The code has a text input on the streaming call that might allow mid-session text, which is worth testing next.
- Echo. A real kiosk speaker feeds the avatar's own voice back into the mic, so it needs echo cancellation in front of the model.
- Maturity. The demo stack is new, pins old library versions, and the setup took real work.

## What I'd do next

`[RESULT]` Adjust to the findings. The likely next steps are to record real webcam sessions at a LiveX-like kiosk and rerun the same harness, measure several conversations per H100 and the INT4 build for cost, test mid-session text input for business logic, and compare against a cascaded speech recognition, LLM and text-to-speech pipeline on the same clips.

## Appendix

- How to reproduce: `modal run --detach modal/2026-12-13-lean-run.py::lean`, then `modal volume get minicpm-o-45-results / results/raw` and `python eval/2026-12-13-metrics.py results/raw`.
- Exact versions: Python, torch, transformers and the model revision are recorded in every run's `summary.json`.
- Raw tables: `results/tables/`.
