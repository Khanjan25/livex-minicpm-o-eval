# Open questions and decisions for Khanjan

2026-12-09. Each has my recommendation. Nothing below has been acted on. Money decisions are yours alone.

## Must decide before any GPU run

1. **Budget tier.**
   - Lean is ≈ $24 and fits the $30 free credit.
   - Full is ≈ $51: adds cost per conversation (Q7), INT4/llama.cpp, an A100 data point and more debugging slack.
   - **Recommend: approve Lean now, then decide on the Full extras Friday night** once Q1 shows which GPU keeps real time. Cost per conversation-hour is the number a startup cares about most, so Q7 is the first extra I'd buy.
   - Please check the credit left in the Modal dashboard.
2. **Approve the test plan's pass/fail bars** (median response ≤ 1.5 s, missed turns < 5%, vision ≥ 80%, zero Chinese leakage in English, p95 compute < 0.85 s per 1 s chunk). These are my judgment, not LiveX's numbers. **Recommend: keep them, and in the report say they're ours.**
3. **Recording the test clips.** About 40 short webcam clips (~35 min of footage, ~1.5 h of your time Thursday) from a shot list I'll write.
   - Is your laptop webcam and mic OK to use?
   - Are you OK with your face and voice in the test set?
   - **Recommend: yes, but keep raw clips out of the repo** (manifest and labels only) and share a few in the report.
4. **Modal setup.** Is the Modal CLI installed and logged in on your laptop (`pip install modal`, `modal setup`)? The `modal run` commands need it. **Recommend: you run the first `download` + `smoke` yourself**, so you see the billing and the setup.

## Decide this week

5. **Python 3.10 vs 3.12.** The model card says tested on 3.10. The official demo's Docker image uses 3.12 + torch 2.8.0. **Recommend: 3.10 as you asked.** Fall back to 3.12 only if the live demo needs it, and note it in the report.
6. **Live demo on Modal or replay-only videos.** The official demo is a Docker Compose stack (gateway, worker, backend) that we'd run without Docker in one Modal container behind a tunnel. That's untested and may eat hours.
   - **Recommend: try it Saturday with a hard stop at noon.**
   - The fallback is replay-generated demo videos (the official `generate_duplex_video`). They're reproducible and enough for the report.
   - Skip the WebRTC/LiveKit demo: it needs extra ports and services that don't map well to Modal **(guess)**.
7. **Cascaded baseline (Whisper → LLM → TTS + separate vision).** Would make the recommendation stronger but costs ~1 day. **Recommend: skip measuring it; discuss it in one page with published numbers.**
8. **Which role this is for** (AI Engineer is the likely one). **Recommend: write for the AI Engineer role:** latency, real-time serving, quality metrics. Add one "deployment" paragraph that also serves the Solution Engineer reading.
9. **Report format.** **Recommend: Markdown in the repo, exported to PDF for the upload box.** 6–8 pages + appendix.
10. **Ask LiveX about AI-tool use?** Neither the email nor the page mentions it. **Recommend: don't email.** Add a one-line "Tools used" note in the report. Your call; I won't email anyone.

## Housekeeping

11. **File naming for code.** I used `YYYY-MM-DD-name` for every file, including Python (it runs fine with `modal run <path>`, verified by importing locally). The exception is `README.md`, which GitHub only renders under that name. **Recommend: keep it that way;** a plain `README.md` is standard.
12. **Repo visibility at submission.** Private now. Before submitting, either make it public or add LiveX reviewers as collaborators. **Recommend: public, with clips excluded.** Only you change this.

## Things I couldn't verify (flagged in the summary)

- Upstream component licenses (Qwen3, Whisper, CosyVoice2, SigLIP2) are from memory.
- L40S vs A100 memory bandwidth, and the ~200 ms human turn gap, are from memory.
- Issues I-1141 and I-1147: read titles only.
- DuplexOmni: read a fetched summary, not the paper.
- Whether `setuptools<81` fixes the librosa import. The smoke test checks it first.
