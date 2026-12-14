# Listen to it

Each video is a test clip with two audio channels on one timeline. The user is on the left and the model's reply on the right, so headphones make overlap easy to hear. Both channels start at the clip's first frame.

Timing is exact to the run's own log. Clips 1 to 5 come from the run on the cascade's terms, fed in real time on an A100, so each reply starts when its audio was really ready plus the 0.2 s playback buffer. Clip 6 comes from the main L40S run, and each reply chunk is placed at the end of its 1 s chunk plus that chunk's measured compute plus the buffer. Neither includes a face model or network, which would push replies a little later.

| Demo | What to listen for | Report section |
|---|---|---|
| [1-interruption.mp4](1-interruption.mp4) | At about 12 s the user says "Sorry, stop. What's two plus two?" and the model keeps telling the dragon story | Does it stop when interrupted? |
| [2-talk-over.mp4](2-talk-over.mp4) | The Everest answer is still playing when the user asks which ocean is largest, so the reply to that question is the rest of the old answer | How long does the user wait? |
| [3-crowd-noise-0db.mp4](3-crowd-noise-0db.mp4) | Crowd chatter as loud as the user, and the model still answers Tokyo and 120 minutes. The cascade never ended a turn on this clip | Compared with a cascade |
| [4-card-swap.mp4](4-card-swap.mp4) | The card changes from STOP to EXIT and the model reads the new card after the follow-up question | Does it see the user? |
| [5-empty-hand.mp4](5-empty-hand.mp4) | The hand is empty and the model says it's holding a pebble | Does it see the user? |
| [6-chinese-opener.mp4](6-chinese-opener.mp4) | With the default reference voice the model starts in Chinese before the user speaks, then answers the cats question in English | Does it speak first at the right times? |

Rebuild them with `python eval/demos.py results/raw results/demos`.
