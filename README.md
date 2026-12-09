# Evaluating MiniCPM-o 4.5 for LiveX real-time avatars

Take-home evaluation: is MiniCPM-o 4.5 (open-source, full-duplex vision + audio + speech) a good fit for real-time conversational avatars that can see the user?

**Status (2026-12-09):** research and plan done; no experiments run yet.

| File | What |
|---|---|
| [docs/2026-12-09-research-summary.md](docs/2026-12-09-research-summary.md) | What the model is, how full-duplex and proactive modes work, published numbers and how they were measured, known issues, license, what matters for an avatar |
| [docs/2026-12-09-test-plan.md](docs/2026-12-09-test-plan.md) | Questions, metrics, inputs, hardware, cost, repo layout, report outline, schedule |
| [docs/2026-12-09-open-questions.md](docs/2026-12-09-open-questions.md) | Decisions pending, with recommendations |
| [modal/2026-12-09-modal-setup.py](modal/2026-12-09-modal-setup.py) | Modal image (Python 3.10, transformers 4.51.0), weight download to a Volume, smoke test. **Draft, not run.** |

Reproduce (spends Modal credit):

```bash
pip install modal==1.7.0 && modal setup
modal run modal/2026-12-09-modal-setup.py::download
modal run modal/2026-12-09-modal-setup.py::smoke            # L40S
modal run modal/2026-12-09-modal-setup.py::smoke --gpu H100
```
