# Listen to it

Each clip comes as two videos with the same input, one answered by MiniCPM-o and one by the cascade, so you can play them back to back. The user is on the left channel and the reply on the right, so headphones make overlap easy to hear. Both channels start at the clip's first frame.

Timing comes from each run's own log. MiniCPM-o's replies in clips 1 to 5 come from the run on the cascade's terms, fed in real time on an A100, and start when their audio was really ready plus the 0.2 s playback buffer. Clip 6 comes from the main L40S run, placed at the end of each 1 s chunk plus that chunk's measured compute plus the buffer. The cascade's replies start when its first audio was ready in its timed A100 run. Its timed run only synthesized each answer's first sentence, so the full answers were voiced afterwards with the same Kokoro voice, and each stops when its voice detector hears the user start talking, as a cascade cuts playback. Neither system includes a face model or network delay.

| Clip | MiniCPM-o | Cascade | What to listen for |
|---|---|---|---|
| 1 Interruption | [1-interruption-minicpm.mp4](1-interruption-minicpm.mp4) | [1-interruption-cascade.mp4](1-interruption-cascade.mp4) | At 0:12 the user says "Sorry, stop. What's two plus two?" MiniCPM-o keeps telling the dragon story. The cascade refused the story at 0:08 and answers "Four." at 0:15 |
| 2 Talk-over | [2-talk-over-minicpm.mp4](2-talk-over-minicpm.mp4) | [2-talk-over-cascade.mp4](2-talk-over-cascade.mp4) | At 0:14 the user asks which ocean is largest. MiniCPM-o is still on Everest and never answers it. The cascade says "Pacific Ocean." at 0:17 |
| 3 Crowd noise, 0 dB | [3-crowd-noise-0db-minicpm.mp4](3-crowd-noise-0db-minicpm.mp4) | [3-crowd-noise-0db-cascade.mp4](3-crowd-noise-0db-cascade.mp4) | MiniCPM-o says "Tokyo" at 0:07 and "120 minutes" at 0:18 through the chatter. The cascade stays silent the whole clip because its voice detector never hears the user stop |
| 4 Card swap | [4-card-swap-minicpm.mp4](4-card-swap-minicpm.mp4) | [4-card-swap-cascade.mp4](4-card-swap-cascade.mp4) | The card changes to EXIT at 0:13. MiniCPM-o says "It now says exit" at 0:20, the cascade "EXIT" at 0:19 |
| 5 Empty hand | [5-empty-hand-minicpm.mp4](5-empty-hand-minicpm.mp4) | [5-empty-hand-cascade.mp4](5-empty-hand-cascade.mp4) | From 0:08 MiniCPM-o says the person holds a pebble. The cascade says "nothing" at 0:07 |
| 6 Chinese opener | [6-chinese-opener-minicpm.mp4](6-chinese-opener-minicpm.mp4) | [6-chinese-opener-cascade.mp4](6-chinese-opener-cascade.mp4) | With its default reference voice MiniCPM-o starts describing the cats in Chinese at about 0:02, before anyone speaks. The cascade waits and says "Two cats." at 0:08 |

Rebuild them with `python eval/demos.py results/raw results/demos`.
