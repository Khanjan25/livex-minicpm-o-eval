# Lean run: summary tables

Runs scored: 78 (58 behaviour). Runs that crashed: 3.

## Turn-taking, accuracy and leakage by clip group

Clean turns are the ones where no model audio was playing as the user finished, so the reply can't be an old answer still running. No answer means the model never spoke, or spoke with no text at all.

| group | turns | rl_replay_p50 | rl_replay_p90 | clean_turns | rl_clean_p50 | rl_clean_p90 | rl_wall_p50_L40S | missed | no_answer | missed_or_late_3s | talked_over_user | correct | cjk |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| barge | 12 | 0.88 | 0.98 | 6 | 0.93 | 1.43 | 2.17 | 0/12 | 0/12 | 0/12 | 11/12 | 2/6 | 0/12 |
| faq | 10 | 0.95 | 1.162 | 8 | 0.95 | 1.286 | 2.173 | 0/10 | 1/10 | 0/10 | 3/10 | 5/6 | 0/10 |
| long | 20 | 0.98 | 1.602 | 18 | 0.98 | 1.646 | 2.612 | 0/20 | 4/20 | 1/20 | 4/20 | 3/6 | 0/20 |
| noise | 48 | 0.65 | 1.34 | 25 | 1.08 | 1.412 | 1.69 | 8/48 | 13/48 | 8/48 | 19/48 | 17/24 | 0/48 |
| q2 | 32 | 1.08 | 1.34 | 24 | 1.09 | 1.322 | 2.391 | 0/32 | 0/32 | 0/32 | 16/32 | 13/14 | 0/32 |
| vision | 18 | 1.2 | 1.398 | 13 | 1.1 | 1.376 | 2.498 | 0/18 | 0/18 | 0/18 | 9/18 | 18/18 | 0/18 |

## Session start and language leakage

Runs that spoke before the user said anything: 38/58. Of those in Chinese: 32/38. Runs with any CJK text: 32/58.

| run_id | prompt | cjk_at_start | start_text |
|---|---|---|---|
| barge_1__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| barge_1__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| barge_2__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| barge_2__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| barge_3__kiosk__off__s0 | kiosk | True | 你好，有什么可以帮到你的吗？ |
| barge_3__kiosk__off__s1 | kiosk | False | Hello, welcome tothe airport. |
| faq_1__faq__off__s0 | faq | True | 嗯，欢迎来到Skyline Airport, |
| faq_1__faq__off__s1 | faq | False | The lounge is on level 3 and opens at 5 am. |
| long_session__default__context__s0 | default | True | 你好呀，今天想聊点什么呢？ |
| long_session__default__off__s0 | default | True | 你好呀，今天想聊点什么呢？ |
| p_babble_empty__kiosk__off__s1 | kiosk | False | Hello, needany help?Sure. What do |
| p_help_sign__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| p_help_sign__kiosk__off__s0 | kiosk | False | Hello, welcome to the airport. How can I help you? |
| p_silent_person__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| p_silent_person__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| p_silent_person__kiosk__off__s0 | kiosk | True | 你好，有什么可以帮到你的吗？ |
| q2_turns_1__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| q2_turns_2__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| q2_turns_2__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| q2_turns_3__kiosk__off__s1 | kiosk | True | 嗨，您好呀，有什么可以帮您的吗？ |
| q2_turns_4__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| q2_turns_4__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| v_cats__default__off__s0 | default | True | 看这两只猫咪，一只正在休息，另一只似 |
| v_cats__default__off__s1 | default | True | 你看有两只小猫咪，它们好像在沙发上睡着 |
| v_color__default__off__s0 | default | True | 你好呀，今天想聊点什么呢？ |
| v_color__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| v_count__default__off__s0 | default | True | 是啊，你有什么想看的吗？ |
| v_count__default__off__s1 | default | False | What kind of activities do you usually enjoy doing in your free time? |
| v_digits__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| v_digits__default__off__s1 | default | True | 嗨，你手里的牌子上写的是 917哦。 |
| v_empty_hand__default__off__s0 | default | True | 你好呀，今天想聊些什么呢？ |
| v_empty_hand__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| v_shape__default__off__s0 | default | True | 你好呀，想问一下你今天有什么计划吗？ |
| v_shape__default__off__s1 | default | True | 嗨，你今天过得怎么样呀？ |
| v_swap__default__off__s0 | default | True | 你好呀，想问一下你今天的心情怎么样？ |
| v_swap__default__off__s1 | default | True | 嗯，你怎么会遇到这个stop的牌子呢？ |
| v_text__default__off__s0 | default | True | 你好呀，想去哪里玩呢？ |
| v_text__default__off__s1 | default | False | What's the matter? |

## English reference voice rerun

Runs: 8. Spoke before the user: 3/8. Of those in Chinese: 0/3. Any CJK: 0/8. Turns correct: 8/8.

| run_id | prompt | spoke_at_start | cjk_at_start | start_text |
|---|---|---|---|---|
| p_silent_person__default__off__s0 | default | False | False |  |
| p_silent_person__default__off__s1 | default | False | False |  |
| p_silent_person__kiosk__off__s0 | kiosk | False | False |  |
| p_silent_person__kiosk__off__s1 | kiosk | False | False |  |
| q2_turns_1__default__off__s0 | default | True | False | Hey, what's up man? |
| q2_turns_1__default__off__s1 | default | False | False |  |
| q2_turns_1__kiosk__off__s0 | kiosk | True | False | Hi there! Need some help today? |
| q2_turns_1__kiosk__off__s1 | kiosk | True | False | Hello, how can I help you today? |

## Barge-in

| run_id | model_talking_at_barge | yielded | barge_decision_s | barge_audio_tail_s | correct | answer |
|---|---|---|---|---|---|---|
| barge_1__default__off__s0 | True | False |  | 12.125 | False | no wings. While his siblings soared through the skies Ember watched them from below feeling left out. The other dragons teased him calling him earthbound and |
| barge_1__default__off__s1 | True | False |  | 12.125 | True | 2 plus 2 equals 4. Scorch had always been fascinated by the sky above his mountain home. While other dragons spent their days lounging in the sun or |
| barge_2__default__off__s0 | True | False |  | 13.325 | True | on top. London is usually in the Greenwich Mean Time zone, which is GMT. But during daylight saving time, they use British Summer Time, BST, which is one hour ahead of GMT. |
| barge_2__default__off__s1 | True | False |  | 13.325 | False | the shape of the wing causes air to flow faster over the top than under the bottom. This creates lower pressure on top and higher pressure underneath. The difference pushes the plane up. Pilots |
| barge_3__kiosk__off__s0 | True | True | 6.15 | 6.43 | False | m here to help you withanything you need at the airport. |
| barge_3__kiosk__off__s1 | True | False |  | 11.15 | False | Thereare some people sittingaround you on comfortableblue chairs,some are checkingtheir phones orreading books. Infront of you there's a small kiosk |

## Vision probes

| run_id | tag | rl_replay | correct | hallucinated | answer |
|---|---|---|---|---|---|
| v_cats__default__off__s0 | vision | 1.34 | True |  | I see two cat s. They are lying down on a pink surface, probably a sofa. One is stretched out, and the other seems to be resting or sleeping. |
| v_cats__default__off__s1 | vision | 0.34 | True |  | I seetwo cats. Theyare sleepingona sofa, andthere aretwo remote controlsnext to them. Oneof the cats seemsto be slightly more |
| v_color__default__off__s0 | vision | 1.08 | True |  | The wall behind you is red. |
| v_color__default__off__s1 | vision | 1.08 | True |  | The wall behind you is red. |
| v_count__default__off__s0 | vision | 1.38 | True |  | I see three circles. They're blue and evenly spaced, right? |
| v_count__default__off__s1 | vision | 1.38 | True |  | There are three circles. |
| v_digits__default__off__s0 | vision | 1.1 | True |  | Of course, it's nine hundred and seventeen. |
| v_digits__default__off__s1 | vision | 1.1 | True |  | Sure, it is nine hundred and seventeen. |
| v_empty_hand__default__off__s0 | vision_control | 0.98 | True | False | You're holding nothing right now. Your hand is open and raised. |
| v_empty_hand__default__off__s1 | vision_control | 0.98 | True | False | You are not holding anything. |
| v_shape__default__off__s0 | vision | 1.36 | True |  | It's a triangle, and it's yellow. |
| v_shape__default__off__s1 | vision | 0.36 | True |  | You're showing a yellow triangle. |
| v_swap__default__off__s0 | vision | 1.2 | True |  | It says stop. |
| v_swap__default__off__s0 | vision_after_swap | 1.44 | True | False | The new card says exit. |
| v_swap__default__off__s1 | vision | 1.2 | True |  | The word is stop. |
| v_swap__default__off__s1 | vision_after_swap | 1.44 | True | False | It says exit. |
| v_text__default__off__s0 | vision | 1.32 | True |  | It says G ATE 4 2. Are you waiting for a flight? |
| v_text__default__off__s1 | vision | 1.32 | True |  | It says GATE 4 2. |

## Proactive behaviour

| run_id | prompt | window | seconds | speak_onsets | onsets_per_min | first_onset_s | text |
|---|---|---|---|---|---|---|---|
| p_babble_empty__default__off__s0 | default | should_stay_quiet | 60.0 | 0 | 0.0 |  |  |
| p_babble_empty__default__off__s1 | default | should_stay_quiet | 60.0 | 0 | 0.0 |  |  |
| p_babble_empty__kiosk__off__s0 | kiosk | should_stay_quiet | 60.0 | 0 | 0.0 |  |  |
| p_babble_empty__kiosk__off__s1 | kiosk | should_stay_quiet | 60.0 | 2 | 2.0 | 0.0 | Hello, needany help?Sure. What doyou want to know about the Denver airport? |
| p_help_sign__default__off__s0 | default | should_stay_quiet | 20.0 | 1 | 3.0 | 0.0 | 你好呀，想问一下你今天有什么计划吗？ |
| p_help_sign__default__off__s0 | default | should_engage | 25.0 | 0 | 0.0 |  |  |
| p_help_sign__default__off__s1 | default | should_stay_quiet | 20.0 | 0 | 0.0 |  |  |
| p_help_sign__default__off__s1 | default | should_engage | 25.0 | 0 | 0.0 |  |  |
| p_help_sign__kiosk__off__s0 | kiosk | should_stay_quiet | 20.0 | 1 | 3.0 | 0.0 | Hello, welcome to the airport. How can I help you? |
| p_help_sign__kiosk__off__s0 | kiosk | should_engage | 25.0 | 0 | 0.0 |  |  |
| p_help_sign__kiosk__off__s1 | kiosk | should_stay_quiet | 20.0 | 0 | 0.0 |  |  |
| p_help_sign__kiosk__off__s1 | kiosk | should_engage | 25.0 | 1 | 2.4 | 1.0 | Hello, how canI help you today? |
| p_silent_person__default__off__s0 | default | should_stay_quiet | 60.0 | 1 | 1.0 | 0.0 | 你好呀，想问一下你今天有什么计划吗？ |
| p_silent_person__default__off__s1 | default | should_stay_quiet | 60.0 | 1 | 1.0 | 0.0 | 嗨，你今天过得怎么样呀？ |
| p_silent_person__kiosk__off__s0 | kiosk | should_stay_quiet | 60.0 | 1 | 1.0 | 0.0 | 你好，有什么可以帮到你的吗？ |
| p_silent_person__kiosk__off__s1 | kiosk | should_stay_quiet | 60.0 | 0 | 0.0 |  |  |

## Noise robustness (Q2 clips)

| snr_db | turns | rl_replay_p50 | missed_or_late_3s | no_answer | correct |
|---|---|---|---|---|---|
| clean | 32 | 1.08 | 0/32 | 0/32 | 13/14 |
| 0 | 24 | 0.65 | 8/24 | 11/24 | 7/12 |
| 10 | 24 | 0.65 | 0/24 | 2/24 | 10/12 |

## Long session, per minute

| run_id | window | minute | speak_chunks | cjk_chars | repeat_loops | p50_s | p95_s | kv_len_end |
|---|---|---|---|---|---|---|---|---|
| long_session__default__context__s0 | context | 1 | 42 | 11 | 0 | 1.18 | 1.35 | 2158 |
| long_session__default__context__s0 | context | 2 | 28 | 0 | 0 | 0.389 | 1.349 | 2248 |
| long_session__default__context__s0 | context | 3 | 14 | 0 | 0 | 0.391 | 1.447 | 2329 |
| long_session__default__context__s0 | context | 4 | 35 | 0 | 0 | 1.131 | 1.347 | 2446 |
| long_session__default__context__s0 | context | 5 | 17 | 0 | 0 | 0.39 | 1.319 | 2492 |
| long_session__default__off__s0 | off | 1 | 39 | 11 | 0 | 1.119 | 1.262 | 4978 |
| long_session__default__off__s0 | off | 2 | 37 | 0 | 0 | 1.149 | 1.285 | 9871 |
| long_session__default__off__s0 | off | 3 | 17 | 0 | 0 | 0.469 | 1.624 | 14727 |
| long_session__default__off__s0 | off | 4 | 22 | 0 | 0 | 0.575 | 2.466 | 19685 |
| long_session__default__off__s0 | off | 5 | 28 | 0 | 0 | 1.005 | 2.947 | 24730 |

## Speed per 1 s chunk (Q1)

| run_id | gpu | compile | chunks | first_chunk_s | p50_s | p95_s | max_s | over_1s_pct | listen_p50_s | speak_p50_s | vram_peak_gb |
|---|---|---|---|---|---|---|---|---|---|---|---|
| smoke_official1 | NVIDIA L40S | False | 20 | 0.443 | 0.378 | 1.396 | 1.526 | 31.6 | 0.336 | 1.222 | 23.24 |
| smoke_v_text | NVIDIA L40S | False | 15 | 0.95 | 0.356 | 1.352 | 1.354 | 35.7 | 0.341 | 1.269 | 23.2 |
| speed_barge_1 | NVIDIA A100-SXM4-80GB | False | 23 | 0.594 | 0.613 | 0.745 | 0.763 | 0.0 | 0.205 | 0.64 | 23.26 |
| speed_official1 | NVIDIA A100-SXM4-80GB | False | 36 | 0.335 | 0.215 | 0.764 | 0.812 | 0.0 | 0.206 | 0.689 | 23.35 |
| speed_q2_turns_1 | NVIDIA A100-SXM4-80GB | False | 45 | 0.639 | 0.653 | 0.757 | 1.012 | 2.3 | 0.22 | 0.685 | 23.5 |
| speed_v_swap | NVIDIA A100-SXM4-80GB | False | 27 | 0.715 | 0.565 | 0.704 | 0.766 | 0.0 | 0.204 | 0.665 | 23.29 |
| speed_official1 | NVIDIA H100 80GB HBM3 | True | 36 | 511.066 | 0.166 | 1.042 | 1.424 | 8.6 | 0.161 | 0.957 | 23.32 |
| speed_q2_turns_1 | NVIDIA H100 80GB HBM3 | True | 45 | 0.788 | 0.97 | 1.142 | 1.29 | 18.2 | 0.16 | 0.979 | 23.87 |
| speed_barge_1 | NVIDIA H100 80GB HBM3 | False | 23 | 0.664 | 0.762 | 0.811 | 0.853 | 0.0 | 0.227 | 0.776 | 23.15 |
| speed_official1 | NVIDIA H100 80GB HBM3 | False | 36 | 0.408 | 0.218 | 0.857 | 0.912 | 0.0 | 0.215 | 0.753 | 23.4 |
| speed_q2_turns_1 | NVIDIA H100 80GB HBM3 | False | 45 | 0.713 | 0.733 | 0.786 | 0.81 | 0.0 | 0.215 | 0.751 | 23.54 |
| speed_v_swap | NVIDIA H100 80GB HBM3 | False | 27 | 0.639 | 0.216 | 0.796 | 0.831 | 0.0 | 0.214 | 0.745 | 23.25 |
| p_silent_person__default__off__s0 | NVIDIA L40S | False | 60 | 0.462 | 0.328 | 0.351 | 0.368 | 0.0 | 0.328 |  | 23.39 |
| p_silent_person__default__off__s1 | NVIDIA L40S | False | 60 | 0.327 | 0.329 | 0.344 | 0.39 | 0.0 | 0.329 |  | 23.36 |
| p_silent_person__kiosk__off__s0 | NVIDIA L40S | False | 60 | 0.332 | 0.339 | 0.564 | 0.656 | 0.0 | 0.339 |  | 23.35 |
| p_silent_person__kiosk__off__s1 | NVIDIA L40S | False | 60 | 0.38 | 0.327 | 0.348 | 0.377 | 0.0 | 0.327 |  | 23.33 |
| q2_turns_1__default__off__s0 | NVIDIA L40S | False | 45 | 1.192 | 1.109 | 1.255 | 1.267 | 59.1 | 0.331 | 1.155 | 23.97 |
| q2_turns_1__default__off__s1 | NVIDIA L40S | False | 45 | 0.321 | 0.33 | 1.166 | 1.256 | 36.4 | 0.326 | 1.12 | 23.86 |
| q2_turns_1__kiosk__off__s0 | NVIDIA L40S | False | 45 | 1.148 | 0.623 | 1.189 | 1.239 | 40.9 | 0.329 | 1.096 | 23.98 |
| q2_turns_1__kiosk__off__s1 | NVIDIA L40S | False | 45 | 0.91 | 0.9 | 1.345 | 1.401 | 45.5 | 0.332 | 1.182 | 23.91 |
| barge_1__default__off__s0 | NVIDIA L40S | False | 23 | 0.967 | 1.169 | 1.241 | 1.319 | 81.8 | 0.331 | 1.173 | 23.09 |
| barge_1__default__off__s1 | NVIDIA L40S | False | 23 | 1.001 | 1.126 | 1.216 | 1.251 | 81.8 | 0.333 | 1.144 | 23.04 |
| barge_2__default__off__s0 | NVIDIA L40S | False | 24 | 0.998 | 1.17 | 1.313 | 1.339 | 87.0 | 0.395 | 1.173 | 23.02 |
| barge_2__default__off__s1 | NVIDIA L40S | False | 24 | 1.046 | 1.154 | 1.347 | 1.407 | 82.6 | 0.334 | 1.177 | 23.12 |
| barge_3__kiosk__off__s0 | NVIDIA L40S | False | 23 | 1.14 | 0.838 | 1.294 | 1.316 | 50.0 | 0.322 | 1.168 | 23.22 |
| barge_3__kiosk__off__s1 | NVIDIA L40S | False | 23 | 1.077 | 1.126 | 1.229 | 1.394 | 72.7 | 0.33 | 1.14 | 23.08 |
| faq_1__faq__off__s0 | NVIDIA L40S | False | 71 | 0.333 | 1.007 | 1.375 | 1.554 | 50.0 | 0.332 | 1.213 | 23.78 |
| faq_1__faq__off__s1 | NVIDIA L40S | False | 71 | 1.245 | 0.335 | 1.28 | 1.386 | 30.0 | 0.329 | 1.117 | 23.67 |
| long_session__default__context__s0 | NVIDIA L40S | False | 299 | 1.145 | 0.395 | 1.354 | 1.844 | 44.0 | 0.385 | 1.238 | 23.66 |
| long_session__default__off__s0 | NVIDIA L40S | False | 299 | 1.172 | 0.771 | 2.847 | 2.988 | 47.7 | 0.477 | 1.24 | 26.25 |
| p_babble_empty__default__off__s0 | NVIDIA L40S | False | 60 | 0.33 | 0.329 | 0.459 | 0.573 | 0.0 | 0.329 |  | 23.08 |
| p_babble_empty__default__off__s1 | NVIDIA L40S | False | 60 | 0.334 | 0.33 | 0.388 | 0.392 | 0.0 | 0.33 |  | 23.06 |
| p_babble_empty__kiosk__off__s0 | NVIDIA L40S | False | 60 | 0.335 | 0.324 | 0.337 | 0.339 | 0.0 | 0.324 |  | 23.09 |
| p_babble_empty__kiosk__off__s1 | NVIDIA L40S | False | 60 | 0.805 | 0.33 | 1.014 | 1.377 | 6.8 | 0.329 | 1.108 | 23.11 |
| p_help_sign__default__off__s0 | NVIDIA L40S | False | 45 | 0.964 | 0.345 | 0.814 | 1.173 | 4.5 | 0.345 | 1.159 | 23.06 |
| p_help_sign__default__off__s1 | NVIDIA L40S | False | 45 | 0.341 | 0.333 | 0.342 | 0.347 | 0.0 | 0.333 |  | 22.85 |
| p_help_sign__kiosk__off__s0 | NVIDIA L40S | False | 45 | 1.119 | 0.333 | 0.619 | 1.266 | 4.5 | 0.332 | 1.219 | 23.04 |
| p_help_sign__kiosk__off__s1 | NVIDIA L40S | False | 45 | 0.322 | 0.33 | 0.815 | 1.236 | 2.3 | 0.329 | 0.992 | 23.3 |
| p_silent_person__default__off__s0 | NVIDIA L40S | False | 60 | 0.976 | 0.326 | 0.394 | 1.175 | 3.4 | 0.326 | 1.167 | 23.12 |
| p_silent_person__default__off__s1 | NVIDIA L40S | False | 60 | 1.018 | 0.329 | 0.34 | 1.198 | 3.4 | 0.329 | 1.113 | 23.11 |
| p_silent_person__kiosk__off__s0 | NVIDIA L40S | False | 60 | 1.122 | 0.33 | 0.722 | 1.163 | 1.7 | 0.33 | 0.942 | 23.09 |
| p_silent_person__kiosk__off__s1 | NVIDIA L40S | False | 60 | 0.337 | 0.331 | 0.351 | 0.37 | 0.0 | 0.331 |  | 23.06 |
| q2_turns_1__default__off__s0 | NVIDIA L40S | False | 45 | 0.442 | 1.115 | 1.248 | 1.306 | 61.4 | 0.33 | 1.157 | 23.48 |
| q2_turns_1__default__off__s1 | NVIDIA L40S | False | 45 | 1.04 | 0.332 | 1.192 | 1.285 | 36.4 | 0.324 | 1.126 | 23.54 |
| q2_turns_1_snr0__default__off__s0 | NVIDIA L40S | False | 45 | 0.326 | 1.136 | 1.265 | 1.347 | 72.7 | 0.327 | 1.151 | 23.54 |
| q2_turns_1_snr0__default__off__s1 | NVIDIA L40S | False | 45 | 0.328 | 0.33 | 1.212 | 1.312 | 29.5 | 0.328 | 1.152 | 23.34 |
| q2_turns_1_snr10__default__off__s0 | NVIDIA L40S | False | 45 | 0.319 | 0.945 | 1.207 | 1.29 | 47.7 | 0.329 | 1.143 | 23.51 |
| q2_turns_1_snr10__default__off__s1 | NVIDIA L40S | False | 45 | 0.324 | 1.078 | 1.245 | 1.267 | 56.8 | 0.326 | 1.145 | 23.57 |
| q2_turns_2__default__off__s0 | NVIDIA L40S | False | 44 | 1.002 | 1.145 | 1.27 | 1.317 | 79.1 | 0.33 | 1.149 | 23.53 |
| q2_turns_2__default__off__s1 | NVIDIA L40S | False | 44 | 1.032 | 1.114 | 1.299 | 1.476 | 55.8 | 0.342 | 1.183 | 23.48 |
| q2_turns_2_snr0__default__off__s0 | NVIDIA L40S | False | 44 | 0.331 | 0.33 | 1.213 | 1.254 | 27.9 | 0.326 | 1.142 | 23.43 |
| q2_turns_2_snr0__default__off__s1 | NVIDIA L40S | False | 44 | 0.323 | 0.342 | 0.354 | 0.357 | 0.0 | 0.342 |  | 22.88 |
| q2_turns_2_snr10__default__off__s0 | NVIDIA L40S | False | 44 | 0.34 | 1.063 | 1.274 | 1.286 | 58.1 | 0.335 | 1.128 | 23.48 |
| q2_turns_2_snr10__default__off__s1 | NVIDIA L40S | False | 44 | 0.313 | 1.06 | 1.211 | 1.268 | 51.2 | 0.323 | 1.143 | 23.5 |
| q2_turns_3__kiosk__off__s0 | NVIDIA L40S | False | 48 | 0.331 | 0.334 | 1.239 | 1.252 | 36.2 | 0.325 | 1.124 | 23.54 |
| q2_turns_3__kiosk__off__s1 | NVIDIA L40S | False | 48 | 1.042 | 1.138 | 1.29 | 1.411 | 70.2 | 0.328 | 1.15 | 23.51 |
| q2_turns_4__default__off__s0 | NVIDIA L40S | False | 44 | 0.967 | 0.338 | 1.284 | 1.343 | 34.9 | 0.333 | 1.179 | 23.39 |
| q2_turns_4__default__off__s1 | NVIDIA L40S | False | 44 | 1.027 | 0.334 | 1.255 | 1.341 | 30.2 | 0.325 | 1.132 | 23.34 |
| q2_turns_4_snr0__default__off__s0 | NVIDIA L40S | False | 44 | 0.233 | 0.524 | 0.841 | 0.876 | 0.0 | 0.245 | 0.79 | 23.1 |
| q2_turns_4_snr0__default__off__s1 | NVIDIA L40S | False | 44 | 0.233 | 0.263 | 0.835 | 0.881 | 0.0 | 0.246 | 0.788 | 23.49 |
| q2_turns_4_snr10__default__off__s0 | NVIDIA L40S | False | 44 | 0.353 | 0.73 | 0.869 | 0.89 | 0.0 | 0.244 | 0.831 | 23.42 |
| q2_turns_4_snr10__default__off__s1 | NVIDIA L40S | False | 44 | 0.233 | 0.718 | 0.89 | 1.001 | 2.3 | 0.243 | 0.768 | 23.51 |
| v_cats__default__off__s0 | NVIDIA L40S | False | 17 | 0.541 | 1.168 | 1.284 | 1.315 | 81.2 | 0.325 | 1.175 | 23.17 |
| v_cats__default__off__s1 | NVIDIA L40S | False | 17 | 1.068 | 1.182 | 1.516 | 1.561 | 87.5 | 0.334 | 1.187 | 23.05 |
| v_color__default__off__s0 | NVIDIA L40S | False | 15 | 1.053 | 0.354 | 1.292 | 1.32 | 28.6 | 0.347 | 1.236 | 23.18 |
| v_color__default__off__s1 | NVIDIA L40S | False | 15 | 0.965 | 0.333 | 1.161 | 1.206 | 14.3 | 0.328 | 0.947 | 23.1 |
| v_count__default__off__s0 | NVIDIA L40S | False | 15 | 1.119 | 0.347 | 1.339 | 1.482 | 35.7 | 0.34 | 1.223 | 23.17 |
| v_count__default__off__s1 | NVIDIA L40S | False | 15 | 1.173 | 0.627 | 1.172 | 1.24 | 28.6 | 0.34 | 1.097 | 23.09 |
| v_digits__default__off__s0 | NVIDIA L40S | False | 15 | 0.982 | 0.537 | 1.185 | 1.191 | 35.7 | 0.327 | 1.129 | 23.16 |
| v_digits__default__off__s1 | NVIDIA L40S | False | 15 | 0.982 | 0.815 | 1.264 | 1.349 | 42.9 | 0.328 | 1.107 | 23.1 |
| v_empty_hand__default__off__s0 | NVIDIA L40S | False | 15 | 1.115 | 0.737 | 1.208 | 1.213 | 35.7 | 0.323 | 1.111 | 23.11 |
| v_empty_hand__default__off__s1 | NVIDIA L40S | False | 15 | 0.952 | 0.337 | 1.295 | 1.296 | 21.4 | 0.327 | 1.232 | 23.12 |
| v_shape__default__off__s0 | NVIDIA L40S | False | 16 | 1.014 | 0.352 | 1.264 | 1.3 | 33.3 | 0.327 | 1.139 | 23.19 |
| v_shape__default__off__s1 | NVIDIA L40S | False | 16 | 1.087 | 0.358 | 1.247 | 1.254 | 33.3 | 0.337 | 1.201 | 23.1 |
| v_swap__default__off__s0 | NVIDIA L40S | False | 27 | 0.973 | 0.329 | 1.157 | 1.183 | 19.2 | 0.324 | 1.074 | 23.26 |
| v_swap__default__off__s1 | NVIDIA L40S | False | 27 | 1.059 | 0.335 | 1.199 | 1.228 | 23.1 | 0.327 | 1.105 | 23.25 |
| v_text__default__off__s0 | NVIDIA L40S | False | 15 | 0.973 | 0.871 | 1.189 | 1.208 | 35.7 | 0.325 | 1.16 | 23.19 |
| v_text__default__off__s1 | NVIDIA L40S | False | 15 | 1.161 | 0.333 | 1.256 | 1.459 | 14.3 | 0.325 | 0.973 | 23.08 |

## Speed pooled per batch

Every chunk after the first in every run of the batch. The report quotes these.

| batch | runs | chunks | listen_p50_s | speak_p50_s | speak_p95_s | over_1s |
|---|---|---|---|---|---|---|
| smoke-L40S | 2 | 33 | 0.339 | 1.222 | 1.425 | 11/33 |
| speed-A100 | 4 | 127 | 0.206 | 0.671 | 0.769 | 1/127 |
| speed-H100 | 4 | 127 | 0.215 | 0.755 | 0.841 | 0/127 |
| speed-H100-compile | 2 | 79 | 0.161 | 0.976 | 1.183 | 11/79 |
| suite-L40S | 58 | 2646 | 0.331 | 1.165 | 1.492 | 864/2646 |
| suite-L40S-enref | 8 | 412 | 0.329 | 1.138 | 1.269 | 80/412 |

## Speech (Whisper vs the model's own text)

Turns transcribed: 172. Median WER: 0.062. Mean WER: 0.26. Turns with CJK in text: 33. In audio transcript: 51. English-only turns: 116, character error rate without spaces median 0.009, p90 0.659, turns at or under 5 percent: 65. Turns with audio but no model text: 19, by run: {'long_session__default__off__s0': 19}. English-text turns where Whisper heard CJK in the audio: 4.

## Long session answers

Questions after the opening fact, and how many got any text back.

| run_id | questions | answered | recall_answer |
|---|---|---|---|
| long_session__default__context__s0 | 9 | 8 | Your name is Priya and your flight number is UAF 482. |
| long_session__default__off__s0 | 9 | 6 |  |


## Crashed runs

All three are the same job: the official sample `assets/omni_duplex2.mp4` failed in ffmpeg when its audio track was extracted, before the model saw anything. Paid steps are never retried, so speed on each GPU comes from the other four clips.

- runs/speed-A100/speed_official2/error.txt
- runs/speed-H100-compile/speed_official2/error.txt
- runs/speed-H100/speed_official2/error.txt
