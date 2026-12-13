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

There are 21 clips. Four ask everyday questions with pauses for the answers. Three ask for a long answer and then interrupt it. Eight are vision questions, including a card that gets swapped mid-clip and an empty hand to check for made-up objects. Three test speaking first, with someone sitting silently, background chatter in an empty room, and a person holding up a sign that says HELP. One gives the model facts in its system prompt and then asks about them. One runs a six-minute session that starts with a name and a flight number and asks for them back at the end. Three of the question clips also get crowd noise mixed in at 10 dB and 0 dB.

The model samples its output, so every behaviour clip runs twice with different seeds. The proactive clips run with two system prompts, the default one and a kiosk greeter prompt. The long session runs with the sliding window off and in its context mode.

Latency in this report means two things. Replay latency is the time from the end of the user's question to the end of the 1 second chunk where the model starts speaking. It doesn't depend on the GPU. Wall-clock latency adds the measured compute for that chunk and a 0.2 second playback buffer, which is what a user would actually wait if the GPU keeps up.

Hardware was Modal. Behaviour tests ran on an L40S. Speed was measured on an L40S, an A100 80GB and an H100, plus one H100 run with torch.compile. The whole run cost `[RESULT]` of Modal's free credit.

## Results

### Does it keep up in real time?

`[RESULT]` Table from the speed section. Compute per 1 second chunk at p50, p95 and max, the share of chunks over 1 second, listening versus speaking chunks, and peak memory, for each GPU. Say which GPU keeps real time with margin.

### How long does the user wait?

`[RESULT]` Replay and wall-clock latency at p50 and p90, missed turns, late turns over 3 seconds, and talk-over, by clip group.

### Does it stop when interrupted?

`[RESULT]` For each barge-in clip, whether the model was talking when the user cut in, how long until it went back to listening, how much queued audio would still play, and whether it answered the new question.

### Does it see the user?

`[RESULT]` Each vision question with the answer and whether it was right. The swapped card shows how fast the model notices a change. The empty hand shows whether it makes things up.

### Does it speak first at the right times?

`[RESULT]` Times it started talking per minute when it should have stayed quiet, and whether it engaged when the HELP sign appeared, for both prompts.

### Is the English speech clean?

`[RESULT]` Whisper transcript of the model's audio against its own text, as word error rate, and any turns with Chinese in the text or the audio.

### How long can a session last?

`[RESULT]` Per-minute table for the six-minute session, with the window off and in context mode. Whether it still remembers the name and flight number at the end.

### Can it hold business facts?

`[RESULT]` Answers to the three questions about the system-prompt facts, one asked early and two asked after about a minute.

### Noise

`[RESULT]` Latency, late turns and accuracy at clean, 10 dB and 0 dB.

## What goes wrong

`[RESULT]` The three or four worst moments from the logs, each with the clip, what the user said, what the model did, and the time.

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
