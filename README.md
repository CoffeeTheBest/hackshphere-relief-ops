# HackShpere 2026 — Flood Relief Camp & Supply Distribution

An agentic relief-planning system that reads messy English and Roman Urdu messages from a text file, extracts operational facts with a local small LLM (`qwen2.5:3b` via Ollama), validates all physical and policy constraints deterministically in plain Python, and renders a 6-area operational plan, flagged message log, and exact API-reported token trace in a Dark Command-Center React UI.

## Architecture
- **Stage 1 (`reading` — Local Ollama `qwen2.5:3b`):** Only language understanding uses the LLM. Initial packs are batched (4 messages/call) and live updates use 1 call per new message. Exact `prompt_eval_count` and `eval_count` from Ollama are recorded in the trace.
- **Stage 2 (Deterministic Engine — 0 Tokens):** Plain Python (`relief_ops/engine.py`) resolves conflicting counts, flags stale/irrelevant messages, rejects trap messages that violate physical/policy rules (with the specific rule cited), and computes all 6 areas (`shelter`, `food`, `transport`, `medical`, `budget`, `shifts`).
- **Frontend (`frontend/`):** React + TypeScript Dark Command-Center dashboard served by FastAPI (`relief_ops/server.py`).

## Single-Command Usage
```bash
# Run initial message pack (or live update message file)
./run.sh sample_pack.txt

# Reset state and run a fresh pack
./run.sh sample_pack.txt --reset
```
The final plan and full trace are automatically exported to `data/plan_and_trace.txt` and `data/plan_and_trace.json`.

## Start the Web Command Center
```bash
.venv/bin/uvicorn relief_ops.server:app --host 127.0.0.1 --port 8000
```
Then open `http://127.0.0.1:8000` in your browser.
