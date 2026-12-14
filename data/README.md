# Test data

Every clip both systems were evaluated on is in this repo, so you can watch and listen to exactly what they saw and heard.

| Path | What |
|---|---|
| `clips/` | All 26 clips as `.mp4` with audio, plus the 16 kHz `.wav` fed to the models, and `manifest.json` with every utterance's start and end time and the expected answers |
| `clip-specs.json` | The scripts the clips were built from |
| `ref_en_dlc_1.wav` | The English reference voice from the official demo, used for the English-voice runs |
| `../results/raw/runs/*/*/model_audio.wav` | MiniCPM-o's spoken replies for every main run, placed on the clip's timeline |
| `../results/demos/` | Five clips answered by both systems, the user and the reply on one timeline, left and right channels |
| `../results/raw/matched/*/model_audio.wav` | MiniCPM-o's replies in the run on the cascade's terms, on the real clock |

## How the clips were made

No webcam footage was recorded, so every clip is synthetic. `modal/lean-run.py` renders a still image for each scene, like a person, a card with text, a shape or a photo, and voices the user's lines with Kokoro TTS in English. Scenes can change mid-clip, for example a card swapped from STOP to EXIT. Noisy copies mix crowd chatter, other synthetic voices talking at once, under the user at 10 dB and 0 dB.

## What each set tests

| Set | Clips | Tests |
|---|---|---|
| Everyday questions | 4 | Reply time, missed turns, talking over the user, correct answers |
| Interruptions | 3 | Whether it stops when the user cuts in during a long answer |
| Vision | 8 | Reading cards and signs, counting, colours, a photo, a swapped card, and an empty hand to catch made-up objects, which turned out ambiguous and isn't scored |
| Speaking first | 3 | A silent person, chatter in an empty room, and a person holding a HELP sign |
| Facts in the prompt | 1 | Answers from airport facts in the system prompt, after small talk |
| Long session | 1 | Five minutes, with a name and flight number to recall at the end |
| Crowd noise | 6 | Three question clips at 10 dB and 0 dB |
