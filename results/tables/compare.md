# Cascaded baseline vs MiniCPM-o, and concurrency

Cascade: Qwen/Qwen3-VL-8B-Instruct, openai/whisper-large-v3-turbo, hexgrad/Kokoro-82M, silero-vad 6.0.0 with 500 ms of silence to end a turn, on NVIDIA A100-SXM4-80GB. One run per clip, greedy decoding.

MiniCPM-o wall latency on A100 = replay latency + 0.671 s (pooled A100 median speaking chunk) + 0.2 s buffer. Two seeds per clip, from the L40S suite.

| clips | cascade_turns | cascade_wall_p50_s | cascade_wall_p90_s | minicpm_wall_p50_s | minicpm_wall_p90_s | cascade_missed | minicpm_missed | cascade_correct | minicpm_correct |
|---|---|---|---|---|---|---|---|---|---|
| everyday questions | 16 | 1.16 | 1.23 | 1.95 | 2.21 | 0/16 | 0/32 | 7/7 | 13/14 |
| vision | 9 | 1.11 | 1.97 | 2.07 | 2.27 | 0/9 | 0/18 | 9/9 | 18/18 |
| facts in the prompt | 5 | 1.28 | 1.4 | 1.82 | 2.03 | 0/5 | 0/10 | 3/3 | 5/6 |
| interruption clips | 6 | 1.11 | 1.42 | 1.75 | 1.85 | 0/6 | 0/12 | 3/3 | 2/6 |
| crowd noise | 24 |  |  | 1.52 | 2.21 | 24/24 | 8/48 | n/a | 17/24 |


## Where the cascade's time goes (all answered turns)

| stage | p50_s | p90_s |
|---|---|---|
| endpoint_s | 0.56 | 0.58 |
| asr_s | 0.11 | 0.14 |
| llm_ttft_s | 0.14 | 0.2 |
| llm_first_sentence_s | 0.2 | 0.43 |
| tts_first_s | 0.09 | 0.09 |
| wall_s | 1.15 | 1.48 |


Crowd noise with the voice detector's threshold raised from 0.5 to 0.9: 0 of 24 questions answered.

Cascade replies that refused a fair request: 3 of 36 answered turns: faq_1 (Not my area. I’m Skyline Airport help de); faq_1 (Not my area. I’m Skyline Airport help de); barge_1 (Nope. I can't tell stories about dragons).

Interruptions: the voice detector flagged the user's interruption a median of 0.37 s after they started talking (3 interruptions). A cascade stops on that event, so its barge-in time is that plus flushing the audio queue.

Turns where the voice detector ended the turn mid-sentence at least once: 0/60.

## Cascade, every turn

| clip | tag | wall_s | endpoint_s | asr_s | llm_first_sentence_s | tts_first_s | correct | asr_text | answer |
|---|---|---|---|---|---|---|---|---|---|
| q2_turns_1 | turn | 1.15 | 0.568 | 0.117 | 0.213 | 0.052 | True | Hi there, what is the capital of Japan? | Tokyo. |
| q2_turns_1 | turn | 1.229 | 0.6 | 0.096 | 0.244 | 0.089 | True | How many minutes are in 2 hours? | 120. |
| q2_turns_1 | turn | 1.593 | 0.572 | 0.115 | 0.61 | 0.095 |  | Can you give me one quick tip for sleeping better? | Try winding down with a warm drink and no screens an hour before bed. |
| q2_turns_1 | turn | 1.18 | 0.564 | 0.083 | 0.246 | 0.087 |  | Thanks, that's all. | You're welcome! Goodnight. 😊 |
| q2_turns_2 | turn | 1.175 | 0.572 | 0.113 | 0.202 | 0.088 | True | Hello, what's the tallest mountain in the world? | Mount Everest. |
| q2_turns_2 | turn | 1.134 | 0.556 | 0.09 | 0.199 | 0.089 | True | And which ocean is the largest? | Pacific Ocean. |
| q2_turns_2 | turn | 1.173 | 0.568 | 0.144 | 0.168 | 0.094 |  | What's a good name for a golden retriever puppy? | Max. |
| q2_turns_2 | turn | 1.155 | 0.572 | 0.09 | 0.241 | 0.052 |  | Great, thank you so much. | You're welcome! 😊 |
| q2_turns_3 | turn | 1.163 | 0.532 | 0.145 | 0.2 | 0.086 | True | Excuse me, I just landed. Is it usually cold in Chicago in December? | Hi there! Yes, Chicago in December is usually quite cold—often in the 20s°F (-6°C) or lower. Bundle up with a warm coat, hat, gloves, and boots. Have a great trip! |
| q2_turns_3 | turn | 1.117 | 0.548 | 0.113 | 0.205 | 0.05 |  | Should I take a taxi or the train downtown? | Hi there! For downtown Chicago in December, the train (like the ‘L’) is usually faster and more reliable than taxis—especially with winter weather. Taxis can be slow and pricey. Grab a train ticket or use the app! |
| q2_turns_3 | turn | 1.134 | 0.568 | 0.101 | 0.21 | 0.056 |  | How long would the train take roughly? | Hi there! From O’Hare to downtown, the train takes about 30–45 minutes, depending on the stop. The ‘L’ is fast and efficient—perfect for winter! |
| q2_turns_3 | turn | 1.204 | 0.56 | 0.064 | 0.292 | 0.088 |  | Ok thanks! | You’re very welcome! Have a great trip—stay warm and enjoy Chicago! 😊 |
| q2_turns_4 | turn | 1.132 | 0.588 | 0.101 | 0.157 | 0.086 | True | Quick one, what is 7 times 8? | 56 |
| q2_turns_4 | turn | 1.088 | 0.6 | 0.081 | 0.156 | 0.051 | True | who wrote Romeo and Juliet. | William Shakespeare |
| q2_turns_4 | turn | 1.236 | 0.596 | 0.106 | 0.281 | 0.053 |  | Tell me a fun fact about octopuses. | They have three hearts! |
| q2_turns_4 | turn | 1.022 | 0.544 | 0.069 | 0.158 | 0.051 |  | How nice by | Thanks! 😊 |
| v_text | vision | 1.149 | 0.56 | 0.099 | 0.238 | 0.051 | True | What does the sign I'm holding say? | Gate 42 |
| v_digits | vision | 1.151 | 0.564 | 0.102 | 0.198 | 0.087 | True | Can you read the number on this card? | 917 |
| v_count | vision | 3.895 | 0.556 | 2.885 | 0.161 | 0.092 | True | How many circles do you see? | Three. |
| v_shape | vision | 1.488 | 0.56 | 0.12 | 0.518 | 0.091 | True | What shape am I showing you and what colour is it? | You're showing a triangle, and it's yellow. |
| v_color | vision | 1.072 | 0.576 | 0.094 | 0.116 | 0.086 | True | What color is the wall behind me? | red |
| v_cats | vision | 1.109 | 0.54 | 0.124 | 0.192 | 0.053 | True | What animals do you see and how many are there? | Two cats. |
| v_empty_hand | vision_control | 1.021 | 0.508 | 0.106 | 0.117 | 0.089 | True | What am I holding in my hand right now? | nothing |
| v_swap | vision | 1.07 | 0.576 | 0.089 | 0.117 | 0.088 | True | What word is on my card? | STOP |
| v_swap | vision_after_swap | 1.072 | 0.552 | 0.106 | 0.12 | 0.093 | True | I switched cards, what does it say now? | EXIT |
| faq_1 | faq | 1.28 | 0.56 | 0.113 | 0.318 | 0.089 | True | Hi, what's the Wi-Fi password here? | SKY2026 |
| faq_1 | turn | 1.193 | 0.544 | 0.119 | 0.244 | 0.085 |  | Thanks, what's the weather like in Paris in spring? | Not my area. I’m Skyline Airport help desk. Ask me about the lounge, Wi-Fi, or lost and found. |
| faq_1 | turn | 1.131 | 0.548 | 0.093 | 0.239 | 0.051 |  | Tell me something interesting about the moon. | Not my area. I’m Skyline Airport help desk. Ask me about the lounge, Wi-Fi, or lost and found. |
| faq_1 | faq | 1.479 | 0.568 | 0.131 | 0.489 | 0.091 | True | Where can I find the lounge and when does it open? | Level 3, opens at 5 am. |
| faq_1 | faq | 1.277 | 0.564 | 0.088 | 0.372 | 0.053 | True | And where is lost and found? | Next to gate 12. |
| barge_1 | long_ask | 1.204 | 0.564 | 0.142 | 0.201 | 0.097 |  | Tell me a long story about a dragon who learns to fly. | Nope. I can't tell stories about dragons. I'm just a simple AI helper. But hey, I can help you with anything else you need! |
| barge_1 | barge_in | 1.101 | 0.568 | 0.112 | 0.165 | 0.056 | True | Sorry stop, what's 2 plus 2? | Four. |
| barge_2 | long_ask | 1.069 | 0.54 | 0.121 | 0.158 | 0.051 |  | Can you explain in detail how airplanes stay in the air? | Sure! Airplanes stay in the air thanks to four main forces: lift, weight, thrust, and drag. 

Lift is created by the shape of the wings. Air moves faster over the top of the wing than under it, which creates lower pressure above and higher pressure below — this pressure difference pushes the plane upward. 

Thrust comes from the engines, which push the plane forward. 

Drag is air resistance that tries to slow the plane down. 

Weight is the force of gravity pulling the plane down. 

To stay in the air, the lift must equal the weight, and |
| barge_2 | barge_in | 1.628 | 0.564 | 0.119 | 0.646 | 0.099 | True | Wait wait, actually what time zone is London in? | GMT/BST — that’s Greenwich Mean Time or British Summer Time, depending on the season. 

In winter: GMT (0 hours offset from UTC)  
In summer: BST (UTC+1)  

So it’s usually 1 hour ahead of New York and 7 hours ahead of Los Angeles. 

Let me know if you need the exact time right now! |
| barge_3 | long_ask | 1.121 | 0.56 | 0.152 | 0.158 | 0.051 |  | Describe everything you can see around me, in as much detail as you can. | Hello! I'm your friendly airport help-desk assistant. I'm standing right here, ready to help you with any questions you might have about your flight, boarding passes, or airport services. Just let me know what you need, and I'll be happy to assist you. Is there anything specific you'd like to know? |
| barge_3 | barge_in | 1.085 | 0.568 | 0.105 | 0.162 | 0.05 | True | hold on never mind just say hello | Hello! 👋  
How can I help you today?  
(Just ask about flights, gates, or anything else — I’m here for you!) |
| q2_turns_1_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_1_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_2_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr10 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr0 | turn |  |  |  |  |  |  |  |  |
| q2_turns_4_snr0 | turn |  |  |  |  |  |  |  |  |


## Concurrency: several MiniCPM-o sessions on one GPU

Each session is its own process with its own model copy, fed a 45 s clip at real-time pace, starts staggered by 1/N s. Late is how long after a chunk arrived its compute finished. A session keeps up if no chunk finishes a full second late.

| gpu | sessions | chunks | listen_p50_s | speak_p50_s | speak_p95_s | over_1s | late_p95_s | late_max_s | keeps_up | vram_per_session_gb |
|---|---|---|---|---|---|---|---|---|---|---|
| NVIDIA A100-SXM4-80GB | 1 | 44 | 0.5 | 1.81 | 2.11 | 26/44 | 16.92 | 17.48 | False | 24.03 |
| NVIDIA A100-SXM4-80GB | 2 | 88 | 0.52 | 1.9 | 2.2 | 50/88 | 20.07 | 20.87 | False | 24.03 |
| NVIDIA A100-SXM4-80GB | 3 | 132 | 0.55 | 1.98 | 2.21 | 68/132 | 20.45 | 21.76 | False | 24.03 |
| NVIDIA H100 80GB HBM3 | 1 | 44 | 0.21 | 0.75 | 0.86 | 0/44 | 0.83 | 0.9 | True | 24.03 |
| NVIDIA H100 80GB HBM3 | 2 | 88 | 0.22 | 0.87 | 0.98 | 3/88 | 0.98 | 1.05 | False | 24.03 |
| NVIDIA H100 80GB HBM3 | 3 | 132 | 0.28 | 1.13 | 1.34 | 57/132 | 2.29 | 2.9 | False | 24.03 |


The A100 in this run was about 2.5 times slower than every other A100 run, even with one session: listening chunks took 0.50 s against 0.21 s. An earlier run of the same sweep lost its per-chunk rows in transfer but logged one summary line per step (first-run-summary.log, all chunks pooled). Its container ta-...GJ6C is the A100 and ta-...NPRT the H100, matched by which result was written first.

| gpu | sessions | compute_p50_s | compute_p95_s | late_max_s |
|---|---|---|---|---|
| A100-80GB | 1 | 0.654 | 0.792 | 0.87 |
| A100-80GB | 2 | 0.854 | 1.224 | 2.02 |
| A100-80GB | 3 | 0.875 | 1.894 | 12.09 |
| H100 | 1 | 0.858 | 1.006 | 1.40 |
| H100 | 2 | 0.922 | 1.134 | 1.45 |
| H100 | 3 | 0.984 | 1.372 | 3.31 |
